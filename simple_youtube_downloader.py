#!/usr/bin/env python3
"""
Simple YouTube Downloader - MP3 or Video only with location selector
"""

from flask import Flask, render_template_string, request, jsonify, send_from_directory
from flask_cors import CORS
import yt_dlp
import os
import threading
import time

app = Flask(__name__)
CORS(app)

# Global status
download_status = {"progress": 0, "status": "idle", "message": ""}

def progress_hook(d):
    if d['status'] == 'downloading':
        if 'total_bytes' in d:
            progress = (d['downloaded_bytes'] / d['total_bytes']) * 100
            download_status['progress'] = round(progress, 1)
            download_status['status'] = 'downloading'
            download_status['message'] = f"Downloading... {progress:.1f}%"
    elif d['status'] == 'finished':
        download_status['progress'] = 100
        download_status['status'] = 'finished'
        download_status['message'] = "Download completed!"

def download_video(url, format_type, download_path):
    try:
        os.makedirs(download_path, exist_ok=True)
        
        if format_type == 'mp3':
            ydl_opts = {
                'outtmpl': f'{download_path}/%(title)s.%(ext)s',
                'format': 'bestaudio[ext=m4a]/bestaudio/best',
                'postprocessors': [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'mp3',
                    'preferredquality': '192',
                }],
                'progress_hooks': [progress_hook],
            }
        else:  # video
            ydl_opts = {
                'outtmpl': f'{download_path}/%(title)s.%(ext)s',
                'format': 'best[height<=720]',
                'progress_hooks': [progress_hook],
            }
        
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])
            
    except Exception as e:
        download_status['status'] = 'error'
        download_status['message'] = f"Error: {str(e)}"

@app.route('/')
def index():
    return render_template_string('''
<!DOCTYPE html>
<html>
<head>
    <title>Simple YouTube Downloader</title>
    <style>
        body { font-family: Arial, sans-serif; max-width: 800px; margin: 50px auto; padding: 20px; }
        .container { background: #f5f5f5; padding: 30px; border-radius: 10px; margin-bottom: 20px; }
        input[type="url"], input[type="text"] { width: 100%; padding: 10px; margin: 10px 0; border: 1px solid #ddd; border-radius: 5px; box-sizing: border-box; }
        .format-buttons { margin: 20px 0; }
        .format-btn { padding: 15px 30px; margin: 10px; border: none; border-radius: 5px; cursor: pointer; font-size: 16px; }
        .mp3-btn { background: #4CAF50; color: white; }
        .video-btn { background: #2196F3; color: white; }
        .format-btn:hover { opacity: 0.8; }
        .progress { margin: 20px 0; }
        .progress-bar { width: 100%; height: 20px; background: #ddd; border-radius: 10px; overflow: hidden; }
        .progress-fill { height: 100%; background: #4CAF50; transition: width 0.3s; }
        .status { margin: 10px 0; font-weight: bold; }
        h1, h2 { text-align: center; color: #333; }
        .location-section { margin: 20px 0; padding: 15px; background: #e8f4f8; border-radius: 5px; }
        .location-presets { margin: 10px 0; }
        .preset-btn { padding: 8px 15px; margin: 5px; background: #007cba; color: white; border: none; border-radius: 3px; cursor: pointer; font-size: 14px; }
        .preset-btn:hover { background: #005a87; }
        .files-section { background: #f9f9f9; padding: 20px; border-radius: 10px; }
        .file-list { max-height: 300px; overflow-y: auto; }
        .file-item { display: flex; justify-content: between; align-items: center; padding: 10px; border-bottom: 1px solid #ddd; }
        .file-info { flex-grow: 1; }
        .file-name { font-weight: bold; }
        .file-size { color: #666; font-size: 12px; }
        .download-btn { padding: 5px 15px; background: #28a745; color: white; border: none; border-radius: 3px; cursor: pointer; }
        .download-btn:hover { background: #218838; }
        .refresh-btn { padding: 10px 20px; background: #6c757d; color: white; border: none; border-radius: 5px; cursor: pointer; margin-bottom: 15px; }
        .refresh-btn:hover { background: #5a6268; }
    </style>
</head>
<body>
    <div class="container">
        <h1>🎬 Simple YouTube Downloader</h1>
        
        <input type="url" id="urlInput" placeholder="Paste YouTube URL here..." />
        
        <div class="location-section">
            <label><strong>📁 Download Location:</strong></label>
            <input type="text" id="locationInput" value="downloads" placeholder="Enter folder path..." />
            <div class="location-presets">
                <button class="preset-btn" onclick="setLocation('downloads')">Default</button>
                <button class="preset-btn" onclick="setLocation('/tmp/music')">Temp</button>
                <button class="preset-btn" onclick="setLocation('/home/music')">Home</button>
                <button class="preset-btn" onclick="setLocation('/var/www/media')">Web</button>
            </div>
        </div>
        
        <div class="format-buttons">
            <button class="format-btn mp3-btn" onclick="download('mp3')">🎵 Download MP3</button>
            <button class="format-btn video-btn" onclick="download('video')">🎥 Download Video</button>
        </div>
        
        <div class="progress">
            <div class="progress-bar">
                <div class="progress-fill" id="progressFill" style="width: 0%"></div>
            </div>
            <div class="status" id="status">Ready to download</div>
        </div>
    </div>

    <div class="files-section">
        <h2>📂 Downloaded Files</h2>
        <button class="refresh-btn" onclick="loadFiles()">🔄 Refresh Files</button>
        <div class="file-list" id="fileList">
            <p>Loading files...</p>
        </div>
    </div>

    <script>
        function setLocation(path) {
            document.getElementById('locationInput').value = path;
        }
        
        function download(format) {
            const url = document.getElementById('urlInput').value;
            const location = document.getElementById('locationInput').value;
            
            if (!url) {
                alert('Please enter a YouTube URL');
                return;
            }
            
            if (!location) {
                alert('Please specify a download location');
                return;
            }
            
            fetch('/download', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({url: url, format: format, location: location})
            });
            
            checkProgress();
        }
        
        function checkProgress() {
            fetch('/status')
                .then(response => response.json())
                .then(data => {
                    document.getElementById('progressFill').style.width = data.progress + '%';
                    document.getElementById('status').textContent = data.message;
                    
                    if (data.status === 'downloading') {
                        setTimeout(checkProgress, 1000);
                    } else if (data.status === 'finished') {
                        setTimeout(loadFiles, 1000); // Refresh file list when done
                    }
                });
        }
        
        function loadFiles() {
            fetch('/files')
                .then(response => response.json())
                .then(files => {
                    const fileList = document.getElementById('fileList');
                    if (files.length === 0) {
                        fileList.innerHTML = '<p>No files found</p>';
                        return;
                    }
                    
                    fileList.innerHTML = files.map(file => `
                        <div class="file-item">
                            <div class="file-info">
                                <div class="file-name">${file.name}</div>
                                <div class="file-size">${formatFileSize(file.size)}</div>
                            </div>
                            <button class="download-btn" onclick="downloadFile('${file.path}')">⬇️ Download</button>
                        </div>
                    `).join('');
                });
        }
        
        function downloadFile(filePath) {
            window.open('/download_file/' + encodeURIComponent(filePath), '_blank');
        }
        
        function formatFileSize(bytes) {
            if (bytes === 0) return '0 Bytes';
            const k = 1024;
            const sizes = ['Bytes', 'KB', 'MB', 'GB'];
            const i = Math.floor(Math.log(bytes) / Math.log(k));
            return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
        }
        
        // Load files when page loads
        window.onload = loadFiles;
    </script>
</body>
</html>
    ''')

@app.route('/download', methods=['POST'])
def download():
    data = request.json
    url = data.get('url')
    format_type = data.get('format')
    download_path = data.get('location', 'downloads')
    
    download_status['progress'] = 0
    download_status['status'] = 'starting'
    download_status['message'] = 'Starting download...'
    
    # Start download in background
    thread = threading.Thread(target=download_video, args=(url, format_type, download_path))
    thread.start()
    
    return jsonify({'status': 'started'})

@app.route('/download_file/<path:filename>')
def download_file(filename):
    try:
        # Get the directory from the filename path
        directory = os.path.dirname(filename) or 'downloads'
        file_only = os.path.basename(filename)
        return send_from_directory(
            directory=directory,
            path=file_only,
            as_attachment=True
        )
    except FileNotFoundError:
        return "File not found", 404

@app.route('/files')
def list_files():
    try:
        files = []
        # List files from common download locations
        locations = ['downloads', '/tmp/music', '/home/music', '/var/www/media']
        
        for location in locations:
            if os.path.exists(location):
                for file in os.listdir(location):
                    if file.endswith(('.mp3', '.mp4', '.m4a')):
                        files.append({
                            'name': file,
                            'path': os.path.join(location, file),
                            'size': os.path.getsize(os.path.join(location, file))
                        })
        
        return jsonify(files)
    except Exception as e:
        return jsonify([])

@app.route('/status')
def status():
    return jsonify(download_status)

if __name__ == '__main__':
    print("🚀 Simple YouTube Downloader starting...")
    print("📱 Open: http://localhost:5000")
    app.run(debug=True, host='0.0.0.0', port=5000)
