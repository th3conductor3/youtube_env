#!/usr/bin/env python3
"""
Enhanced YouTube Downloader Web App
A feature-rich web interface for downloading YouTube videos and playlists.
"""

from flask import Flask, render_template_string, request, jsonify, send_file, send_from_directory
import os
import yt_dlp
import subprocess
from pathlib import Path
import threading
import time
import json
import re
from urllib.parse import urlparse, parse_qs
import shutil

app = Flask(__name__)

# Global status tracking
download_status = {
    'active': False,
    'progress': '',
    'current_video': '',
    'total_videos': 0,
    'completed_videos': 0,
    'error': None,
    'current_file': '',
    'download_speed': '',
    'eta': ''
}

class ProgressHook:
    def __init__(self):
        self.current_video = ""
    
    def __call__(self, d):
        global download_status
        if d['status'] == 'downloading':
            download_status['current_file'] = d.get('filename', '').split('/')[-1]
            download_status['download_speed'] = d.get('_speed_str', '')
            download_status['eta'] = d.get('_eta_str', '')
            
            if 'total_bytes' in d:
                downloaded = d.get('downloaded_bytes', 0)
                total = d['total_bytes']
                percent = (downloaded / total) * 100 if total > 0 else 0
                download_status['progress'] = f"{percent:.1f}%"
            elif 'total_bytes_estimate' in d:
                downloaded = d.get('downloaded_bytes', 0)
                total = d['total_bytes_estimate']
                percent = (downloaded / total) * 100 if total > 0 else 0
                download_status['progress'] = f"~{percent:.1f}%"

def get_video_info(url):
    """Get video information without downloading"""
    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
    }
    
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        try:
            info = ydl.extract_info(url, download=False)
            
            # Handle playlist
            if 'entries' in info:
                return {
                    'type': 'playlist',
                    'title': info.get('title', 'Unknown Playlist'),
                    'video_count': len(info['entries']),
                    'uploader': info.get('uploader', 'Unknown'),
                    'entries': [
                        {
                            'title': entry.get('title', 'Unknown'),
                            'duration': entry.get('duration', 0),
                            'id': entry.get('id', '')
                        } for entry in info['entries'][:10]  # Show first 10
                    ]
                }
            else:
                # Single video
                return {
                    'type': 'video',
                    'title': info.get('title', 'Unknown'),
                    'duration': info.get('duration', 0),
                    'uploader': info.get('uploader', 'Unknown'),
                    'view_count': info.get('view_count', 0),
                    'upload_date': info.get('upload_date', 'Unknown'),
                    'description': info.get('description', '')[:300] + '...' if info.get('description') else '',
                    'thumbnail': info.get('thumbnail', ''),
                    'formats': [
                        {
                            'format_id': f.get('format_id', ''),
                            'ext': f.get('ext', ''),
                            'resolution': f.get('resolution', 'audio only' if f.get('vcodec') == 'none' else 'unknown'),
                            'filesize': f.get('filesize', 0),
                        } for f in info.get('formats', [])
                    ]
                }
        except Exception as e:
            return {'error': str(e)}

def download_videos(urls, output_folder, options):
    """Download videos using yt-dlp with advanced options"""
    global download_status
    
    try:
        Path(output_folder).mkdir(parents=True, exist_ok=True)
        
        download_status['total_videos'] = len(urls)
        download_status['completed_videos'] = 0
        
        # Build yt-dlp options
        ydl_opts = {
            'outtmpl': os.path.join(output_folder, options.get('filename_template', '%(title)s.%(ext)s')),
            'ignoreerrors': True,
            'progress_hooks': [ProgressHook()],
        }
        
        # Format selection
        quality = options.get('quality', 'best')
        audio_only = options.get('audio_only', False)
        
        if audio_only:
            ydl_opts['format'] = 'bestaudio/best'
            ydl_opts['postprocessors'] = [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': options.get('audio_format', 'mp3'),
                'preferredquality': options.get('audio_quality', '192'),
            }]
        else:
            if quality == 'best':
                ydl_opts['format'] = 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best'
            elif quality == 'worst':
                ydl_opts['format'] = 'worst[ext=mp4]/worst'
            elif quality.endswith('p'):
                height = quality[:-1]
                ydl_opts['format'] = f'bestvideo[height<={height}][ext=mp4]+bestaudio[ext=m4a]/best[height<={height}][ext=mp4]'
            else:
                ydl_opts['format'] = quality
        
        # Additional options
        if options.get('write_subtitles'):
            ydl_opts['writesubtitles'] = True
            ydl_opts['writeautomaticsub'] = True
            ydl_opts['subtitleslangs'] = options.get('subtitle_langs', ['en'])
        
        if options.get('write_info'):
            ydl_opts['writeinfojson'] = True
        
        if options.get('write_thumbnail'):
            ydl_opts['writethumbnail'] = True
        
        # Age limit
        if options.get('age_limit'):
            ydl_opts['age_limit'] = int(options['age_limit'])
        
        # Date filters
        if options.get('date_after'):
            ydl_opts['dateafter'] = options['date_after']
        if options.get('date_before'):
            ydl_opts['datebefore'] = options['date_before']
        
        # Download videos
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            for i, url in enumerate(urls):
                if not download_status['active']:
                    break
                    
                download_status['current_video'] = f"Video {i+1}/{len(urls)}"
                
                try:
                    ydl.download([url])
                    download_status['completed_videos'] += 1
                except Exception as e:
                    print(f"Error downloading {url}: {e}")
        
        download_status['progress'] = "Complete!"
        
        # Handle video stitching if requested
        if options.get('enable_stitching') and download_status['completed_videos'] > 1:
            download_status['progress'] = "Stitching videos..."
            try:
                stitch_success = stitch_videos_with_ffmpeg(output_folder, os.path.join(output_folder, "combined.mp4"))
                if stitch_success:
                    download_status['progress'] = "Complete with stitching!"
                else:
                    download_status['progress'] = "Complete (stitching failed)"
            except Exception as e:
                print(f"Stitching error: {e}")
                download_status['progress'] = "Complete (stitching failed)"
        
    except Exception as e:
        download_status['error'] = str(e)
    finally:
        download_status['active'] = False


def stitch_videos_with_ffmpeg(input_folder, output_file):
    """Stitch videos together using FFmpeg"""
    video_files = sorted([f for f in os.listdir(input_folder) if f.endswith(('.mp4', '.mkv', '.webm'))])
    
    if len(video_files) <= 1:
        print("⚠️  Not enough videos to stitch (need at least 2)")
        return False
    
    list_file_path = os.path.join(input_folder, 'video_list.txt')
    
    try:
        with open(list_file_path, 'w') as list_file:
            for video in video_files:
                video_path = os.path.abspath(os.path.join(input_folder, video))
                escaped_path = video_path.replace("'", "'\"'\"'")
                list_file.write(f"file '{escaped_path}'\n")
        
        ffmpeg_command = [
            'ffmpeg', '-f', 'concat', '-safe', '0', '-i', list_file_path,
            '-c', 'copy', '-avoid_negative_ts', 'make_zero', output_file, '-y'
        ]
        
        result = subprocess.run(ffmpeg_command, check=True, capture_output=True, text=True)
        print(f"✅ Successfully stitched {len(video_files)} videos into {output_file}")
        
        # Clean up list file
        os.remove(list_file_path)
        return True
        
    except subprocess.CalledProcessError as e:
        print(f"❌ FFmpeg error: {e}")
        print(f"FFmpeg stderr: {e.stderr}")
        return False
    except FileNotFoundError:
        print("❌ FFmpeg not found. Please install FFmpeg to use video stitching.")
        return False
    except Exception as e:
        print(f"❌ Unexpected error during stitching: {e}")
        return False

@app.route('/')
def index():
    return render_template_string('''
<!DOCTYPE html>
<html>
<head>
    <title>🎬 Enhanced YouTube Downloader</title>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <style>
        * { box-sizing: border-box; }
        body { 
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; 
            max-width: 1200px; 
            margin: 0 auto; 
            padding: 20px; 
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            color: #333;
        }
        .container {
            background: white;
            border-radius: 15px;
            padding: 30px;
            box-shadow: 0 10px 30px rgba(0,0,0,0.2);
        }
        h1 { 
            text-align: center; 
            color: #333; 
            margin-bottom: 30px;
            font-size: 2.5em;
        }
        .tabs {
            display: flex;
            margin-bottom: 20px;
            border-bottom: 2px solid #eee;
        }
        .tab {
            padding: 15px 25px;
            cursor: pointer;
            border: none;
            background: none;
            font-size: 16px;
            color: #666;
            border-bottom: 3px solid transparent;
            transition: all 0.3s;
        }
        .tab.active {
            color: #667eea;
            border-bottom-color: #667eea;
            font-weight: bold;
        }
        .tab-content {
            display: none;
        }
        .tab-content.active {
            display: block;
        }
        .form-group { 
            margin: 20px 0; 
        }
        .form-row {
            display: flex;
            gap: 15px;
            align-items: center;
        }
        .form-row > * {
            flex: 1;
        }
        label { 
            display: block; 
            margin-bottom: 8px; 
            font-weight: 600;
            color: #555;
        }
        input, textarea, select { 
            width: 100%; 
            padding: 12px; 
            border: 2px solid #ddd;
            border-radius: 8px;
            font-size: 16px;
            transition: border-color 0.3s;
        }
        input:focus, textarea:focus, select:focus {
            outline: none;
            border-color: #667eea;
            box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.1);
        }
        .btn { 
            background: linear-gradient(45deg, #667eea, #764ba2);
            color: white; 
            padding: 15px 30px; 
            border: none; 
            border-radius: 8px;
            cursor: pointer; 
            font-size: 16px;
            font-weight: 600;
            transition: transform 0.2s;
            margin: 5px;
        }
        .btn:hover { 
            transform: translateY(-2px);
            box-shadow: 0 5px 15px rgba(102, 126, 234, 0.3);
        }
        .btn:disabled { 
            background: #ccc; 
            cursor: not-allowed;
            transform: none;
        }
        .btn-secondary {
            background: linear-gradient(45deg, #95a5a6, #7f8c8d);
        }
        .btn-danger {
            background: linear-gradient(45deg, #e74c3c, #c0392b);
        }
        .status { 
            padding: 20px; 
            margin: 20px 0; 
            border-radius: 10px;
            border-left: 5px solid;
        }
        .status.active { 
            background: #e3f2fd; 
            border-color: #2196f3;
        }
        .status.error { 
            background: #ffebee; 
            border-color: #f44336;
        }
        .status.complete { 
            background: #e8f5e8; 
            border-color: #4caf50;
        }
        .video-info {
            background: #f8f9fa;
            padding: 20px;
            border-radius: 10px;
            margin: 20px 0;
            border: 1px solid #dee2e6;
        }
        .video-info img {
            max-width: 200px;
            border-radius: 8px;
            margin-bottom: 15px;
        }
        .format-list {
            max-height: 200px;
            overflow-y: auto;
            border: 1px solid #ddd;
            border-radius: 5px;
            padding: 10px;
            background: #f9f9f9;
        }
        .format-item {
            padding: 5px;
            margin: 2px 0;
            background: white;
            border-radius: 3px;
            border: 1px solid #eee;
            font-family: monospace;
            font-size: 12px;
        }
        .downloads { 
            margin-top: 30px; 
        }
        .download-item { 
            padding: 15px; 
            border: 1px solid #ddd; 
            margin: 10px 0;
            border-radius: 8px;
            background: #fafafa;
            display: flex;
            justify-content: between;
            align-items: center;
        }
        .download-info {
            flex: 1;
        }
        .download-actions {
            margin-left: 15px;
        }
        .checkbox-group {
            display: flex;
            flex-wrap: wrap;
            gap: 15px;
            margin-top: 10px;
        }
        .checkbox-item {
            display: flex;
            align-items: center;
            gap: 8px;
        }
        .progress-bar {
            width: 100%;
            height: 20px;
            background: #eee;
            border-radius: 10px;
            overflow: hidden;
            margin: 10px 0;
        }
        .progress-fill {
            height: 100%;
            background: linear-gradient(45deg, #667eea, #764ba2);
            transition: width 0.3s;
            display: flex;
            align-items: center;
            justify-content: center;
            color: white;
            font-size: 12px;
            font-weight: bold;
        }
        .advanced-options {
            background: #f8f9fa;
            padding: 20px;
            border-radius: 10px;
            margin: 20px 0;
            border: 1px solid #dee2e6;
        }
        .advanced-options h3 {
            margin-top: 0;
            color: #495057;
        }
        @media (max-width: 768px) {
            .container { padding: 15px; }
            .form-row { flex-direction: column; }
            .tabs { flex-wrap: wrap; }
            .btn { width: 100%; margin: 5px 0; }
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>🎬 Enhanced YouTube Downloader</h1>
        
        <div class="tabs">
            <button class="tab active" onclick="showTab('download')">📥 Download</button>
            <button class="tab" onclick="showTab('info')">ℹ️ Video Info</button>
            <button class="tab" onclick="showTab('search')">🔍 Search</button>
            <button class="tab" onclick="showTab('files')">📁 Files</button>
        </div>
        
        <!-- Download Tab -->
        <div id="download-tab" class="tab-content active">
            <form id="downloadForm">
                <div class="form-group">
                    <label>📋 URLs (one per line):</label>
                    <textarea id="urls" rows="4" placeholder="https://youtube.com/watch?v=...
https://youtube.com/playlist?list=...
https://youtu.be/..."></textarea>
                </div>
                
                <div class="form-row">
                    <div class="form-group">
                        <label>📁 Output Folder:</label>
                        <input type="text" id="folder" value="downloads" placeholder="downloads">
                    </div>
                    <div class="form-group">
                        <label>🎥 Quality:</label>
                        <select id="quality">
                            <option value="best">Best Quality</option>
                            <option value="1080p">1080p</option>
                            <option value="720p">720p</option>
                            <option value="480p">480p</option>
                            <option value="360p">360p</option>
                            <option value="worst">Worst Quality</option>
                        </select>
                    </div>
                </div>
                
                <div class="checkbox-group">
                    <div class="checkbox-item">
                        <input type="checkbox" id="audio_only">
                        <label for="audio_only">🎵 Audio Only (MP3)</label>
                    </div>
                    <div class="checkbox-item">
                        <input type="checkbox" id="enable_stitching">
                        <label for="enable_stitching">🧩 Stitch Videos (combine multiple videos)</label>
                    </div>
                    <div class="checkbox-item">
                        <input type="checkbox" id="write_subtitles">
                        <label for="write_subtitles">📝 Download Subtitles</label>
                    </div>
                    <div class="checkbox-item">
                        <input type="checkbox" id="write_info">
                        <label for="write_info">📊 Save Metadata</label>
                    </div>
                    <div class="checkbox-item">
                        <input type="checkbox" id="write_thumbnail">
                        <label for="write_thumbnail">🖼️ Save Thumbnail</label>
                    </div>
                </div>
                
                <div class="advanced-options" style="display: none;" id="advanced-options">
                    <h3>⚙️ Advanced Options</h3>
                    <div class="form-row">
                        <div class="form-group">
                            <label>📝 Filename Template:</label>
                            <input type="text" id="filename_template" value="%(title)s.%(ext)s" 
                                   placeholder="%(title)s.%(ext)s">
                        </div>
                        <div class="form-group">
                            <label>🎵 Audio Format (if audio only):</label>
                            <select id="audio_format">
                                <option value="mp3">MP3</option>
                                <option value="m4a">M4A</option>
                                <option value="wav">WAV</option>
                                <option value="flac">FLAC</option>
                            </select>
                        </div>
                    </div>
                    <div class="form-row">
                        <div class="form-group">
                            <label>🎚️ Audio Quality (kbps):</label>
                            <select id="audio_quality">
                                <option value="320">320 kbps</option>
                                <option value="256">256 kbps</option>
                                <option value="192" selected>192 kbps</option>
                                <option value="128">128 kbps</option>
                                <option value="96">96 kbps</option>
                            </select>
                        </div>
                        <div class="form-group">
                            <label>🔞 Age Limit:</label>
                            <select id="age_limit">
                                <option value="">No limit</option>
                                <option value="13">13+</option>
                                <option value="18">18+</option>
                            </select>
                        </div>
                    </div>
                </div>
                
                <div class="form-group">
                    <button type="button" onclick="toggleAdvanced()">⚙️ Advanced Options</button>
                    <button type="submit" id="downloadBtn" class="btn">🚀 Start Download</button>
                    <button type="button" id="stopBtn" class="btn btn-danger" onclick="stopDownload()" disabled>⏹️ Stop</button>
                </div>
            </form>
        </div>
        
        <!-- Video Info Tab -->
        <div id="info-tab" class="tab-content">
            <div class="form-group">
                <label>🔗 YouTube URL:</label>
                <input type="text" id="info-url" placeholder="Enter YouTube URL to get info">
                <button class="btn btn-secondary" onclick="getVideoInfo()">📊 Get Info</button>
            </div>
            <div id="video-info-display"></div>
        </div>
        
        <!-- Search Tab -->
        <div id="search-tab" class="tab-content">
            <div class="form-group">
                <label>🔍 Search Query:</label>
                <input type="text" id="search-query" placeholder="Enter search terms">
                <div class="form-row">
                    <div class="form-group">
                        <label>📊 Max Results:</label>
                        <select id="search-results">
                            <option value="5">5</option>
                            <option value="10">10</option>
                            <option value="20">20</option>
                            <option value="50">50</option>
                        </select>
                    </div>
                    <div class="form-group">
                        <button class="btn" onclick="searchYouTube()">🔍 Search & Download</button>
                    </div>
                </div>
            </div>
        </div>
        
        <!-- Files Tab -->
        <div id="files-tab" class="tab-content">
            <div class="downloads">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <h3>📁 Downloaded Files</h3>
                    <button class="btn btn-secondary" onclick="refreshFiles()">🔄 Refresh</button>
                </div>
                <div id="fileList"></div>
            </div>
        </div>
        
        <div id="status"></div>
    </div>

    <script>
        let statusInterval;
        
        function showTab(tabName) {
            // Hide all tabs
            document.querySelectorAll('.tab-content').forEach(tab => tab.classList.remove('active'));
            document.querySelectorAll('.tab').forEach(tab => tab.classList.remove('active'));
            
            // Show selected tab
            document.getElementById(tabName + '-tab').classList.add('active');
            event.target.classList.add('active');
        }
        
        function toggleAdvanced() {
            const advanced = document.getElementById('advanced-options');
            advanced.style.display = advanced.style.display === 'none' ? 'block' : 'none';
        }
        
        document.getElementById('downloadForm').onsubmit = function(e) {
            e.preventDefault();
            startDownload();
        };
        
        function startDownload() {
            const urls = document.getElementById('urls').value.trim().split('\\n').filter(u => u);
            const folder = document.getElementById('folder').value || 'downloads';
            
            const options = {
                quality: document.getElementById('quality').value,
                audio_only: document.getElementById('audio_only').checked,
                enable_stitching: document.getElementById('enable_stitching').checked,
                write_subtitles: document.getElementById('write_subtitles').checked,
                write_info: document.getElementById('write_info').checked,
                write_thumbnail: document.getElementById('write_thumbnail').checked,
                filename_template: document.getElementById('filename_template').value,
                audio_format: document.getElementById('audio_format').value,
                audio_quality: document.getElementById('audio_quality').value,
                age_limit: document.getElementById('age_limit').value,
            };
            
            if (!urls.length) {
                alert('Please enter at least one URL');
                return;
            }
            
            fetch('/download', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({urls, folder, options})
            })
            .then(r => r.json())
            .then(data => {
                if (data.success) {
                    document.getElementById('downloadBtn').disabled = true;
                    document.getElementById('stopBtn').disabled = false;
                    startStatusCheck();
                } else {
                    alert('Error: ' + data.error);
                }
            });
        }
        
        function stopDownload() {
            fetch('/stop', {method: 'POST'})
            .then(() => {
                document.getElementById('downloadBtn').disabled = false;
                document.getElementById('stopBtn').disabled = true;
                clearInterval(statusInterval);
            });
        }
        
        function startStatusCheck() {
            statusInterval = setInterval(() => {
                fetch('/status')
                .then(r => r.json())
                .then(data => {
                    const statusDiv = document.getElementById('status');
                    
                    if (data.active) {
                        statusDiv.className = 'status active';
                        statusDiv.innerHTML = `
                            <h3>📥 Downloading...</h3>
                            <div class="progress-bar">
                                <div class="progress-fill" style="width: ${data.progress.replace('%', '') || 0}%">
                                    ${data.progress}
                                </div>
                            </div>
                            <p><strong>Current:</strong> ${data.current_video}</p>
                            <p><strong>File:</strong> ${data.current_file}</p>
                            <p><strong>Speed:</strong> ${data.download_speed} | <strong>ETA:</strong> ${data.eta}</p>
                            <p><strong>Progress:</strong> ${data.completed_videos}/${data.total_videos} videos completed</p>
                        `;
                    } else if (data.error) {
                        statusDiv.className = 'status error';
                        statusDiv.innerHTML = `<h3>❌ Error</h3><p>${data.error}</p>`;
                        clearInterval(statusInterval);
                        document.getElementById('downloadBtn').disabled = false;
                        document.getElementById('stopBtn').disabled = true;
                    } else if (data.progress === 'Complete!') {
                        statusDiv.className = 'status complete';
                        statusDiv.innerHTML = `<h3>✅ Complete!</h3><p>Downloaded ${data.completed_videos} videos successfully.</p>`;
                        clearInterval(statusInterval);
                        document.getElementById('downloadBtn').disabled = false;
                        document.getElementById('stopBtn').disabled = true;
                        refreshFiles();
                    }
                });
            }, 1000);
        }
        
        function getVideoInfo() {
            const url = document.getElementById('info-url').value.trim();
            if (!url) {
                alert('Please enter a URL');
                return;
            }
            
            fetch('/video-info', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({url})
            })
            .then(r => r.json())
            .then(data => {
                const display = document.getElementById('video-info-display');
                
                if (data.error) {
                    display.innerHTML = `<div class="status error"><h3>❌ Error</h3><p>${data.error}</p></div>`;
                    return;
                }
                
                if (data.type === 'playlist') {
                    display.innerHTML = `
                        <div class="video-info">
                            <h3>📋 Playlist Information</h3>
                            <p><strong>Title:</strong> ${data.title}</p>
                            <p><strong>Uploader:</strong> ${data.uploader}</p>
                            <p><strong>Video Count:</strong> ${data.video_count}</p>
                            <h4>First 10 videos:</h4>
                            <div class="format-list">
                                ${data.entries.map((entry, i) => 
                                    `<div class="format-item">${i+1}. ${entry.title} (${entry.duration}s)</div>`
                                ).join('')}
                            </div>
                        </div>
                    `;
                } else {
                    display.innerHTML = `
                        <div class="video-info">
                            <h3>📺 Video Information</h3>
                            ${data.thumbnail ? `<img src="${data.thumbnail}" alt="Thumbnail">` : ''}
                            <p><strong>Title:</strong> ${data.title}</p>
                            <p><strong>Uploader:</strong> ${data.uploader}</p>
                            <p><strong>Duration:</strong> ${data.duration} seconds</p>
                            <p><strong>Views:</strong> ${data.view_count?.toLocaleString() || 'Unknown'}</p>
                            <p><strong>Upload Date:</strong> ${data.upload_date}</p>
                            <p><strong>Description:</strong> ${data.description}</p>
                            
                            <h4>Available Formats:</h4>
                            <div class="format-list">
                                ${data.formats.map(format => 
                                    `<div class="format-item">
                                        ${format.format_id} | ${format.ext} | ${format.resolution} 
                                        ${format.filesize ? `| ${(format.filesize / 1024 / 1024).toFixed(1)} MB` : ''}
                                    </div>`
                                ).join('')}
                            </div>
                        </div>
                    `;
                }
            });
        }
        
        function searchYouTube() {
            const query = document.getElementById('search-query').value.trim();
            const maxResults = document.getElementById('search-results').value;
            
            if (!query) {
                alert('Please enter a search query');
                return;
            }
            
            // Use search as download URLs
            const searchUrl = `ytsearch${maxResults}:${query}`;
            document.getElementById('urls').value = searchUrl;
            
            // Switch to download tab
            showTab('download');
            document.querySelector('[onclick="showTab(\'download\')"]').click();
        }
        
        function refreshFiles() {
            fetch('/files')
            .then(r => r.json())
            .then(data => {
                const fileList = document.getElementById('fileList');
                if (data.files.length === 0) {
                    fileList.innerHTML = '<p>No files found. Start downloading to see files here.</p>';
                    return;
                }
                
                fileList.innerHTML = data.files.map(file => 
                    `<div class="download-item">
                        <div class="download-info">
                            <strong>${file.name}</strong><br>
                            <small>Size: ${file.size} | Modified: ${file.modified}</small>
                        </div>
                        <div class="download-actions">
                            <a href="/download-file/${encodeURIComponent(file.path)}" 
                               class="btn btn-secondary" download>📥 Download</a>
                        </div>
                    </div>`
                ).join('');
            });
        }
        
        // Load files on page load
        refreshFiles();
    </script>
</body>
</html>
    ''')

@app.route('/download', methods=['POST'])
def start_download():
    global download_status
    
    if download_status['active']:
        return jsonify({'success': False, 'error': 'Download already in progress'})
    
    data = request.json
    urls = data.get('urls', [])
    folder = data.get('folder', 'downloads')
    options = data.get('options', {})
    
    if not urls:
        return jsonify({'success': False, 'error': 'No URLs provided'})
    
    download_status = {
        'active': True,
        'progress': 'Starting...',
        'current_video': '',
        'total_videos': 0,
        'completed_videos': 0,
        'error': None,
        'current_file': '',
        'download_speed': '',
        'eta': ''
    }
    
    # Start download in background thread
    thread = threading.Thread(target=download_videos, args=(urls, folder, options))
    thread.daemon = True
    thread.start()
    
    return jsonify({'success': True})

@app.route('/stop', methods=['POST'])
def stop_download():
    global download_status
    download_status['active'] = False
    return jsonify({'success': True})

@app.route('/status')
def get_status():
    return jsonify(download_status)

@app.route('/video-info', methods=['POST'])
def video_info():
    data = request.json
    url = data.get('url', '')
    
    if not url:
        return jsonify({'error': 'No URL provided'})
    
    info = get_video_info(url)
    return jsonify(info)

@app.route('/files')
def list_files():
    files = []
    downloads_dir = Path('downloads')
    
    if downloads_dir.exists():
        for file_path in downloads_dir.rglob('*'):
            if file_path.is_file():
                size = file_path.stat().st_size
                modified = time.ctime(file_path.stat().st_mtime)
                
                if size > 1024 * 1024:
                    size_str = f'{size / (1024*1024):.1f} MB'
                elif size > 1024:
                    size_str = f'{size / 1024:.1f} KB'
                else:
                    size_str = f'{size} B'
                
                files.append({
                    'name': file_path.name,
                    'path': str(file_path),
                    'size': size_str,
                    'modified': modified
                })
    
    # Sort by modification time (newest first)
    files.sort(key=lambda x: x['modified'], reverse=True)
    
    return jsonify({'files': files})

@app.route('/download-file/<path:filepath>')
def download_file(filepath):
    try:
        return send_file(filepath, as_attachment=True)
    except FileNotFoundError:
        return "File not found", 404

if __name__ == '__main__':
    print("🚀 Starting Enhanced YouTube Downloader Web App...")
    print("📱 Open http://localhost:5000 in your browser")
    print("✨ Features: Video info, search, advanced options, progress tracking")
    app.run(debug=True, host='0.0.0.0', port=5000)