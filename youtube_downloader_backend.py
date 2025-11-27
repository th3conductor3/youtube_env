#!/usr/bin/env python3
"""
YouTube Downloader Pro - Advanced Backend
Modern Flask backend with comprehensive API for the YouTube Downloader frontend.
"""

from flask import Flask, render_template, request, jsonify, send_file, send_from_directory
from flask_cors import CORS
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
import logging
import sys
from datetime import datetime

app = Flask(__name__)
CORS(app)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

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
    'eta': '',
    'start_time': None,
    'playlist_title': '',
    'stitching_enabled': False,
    'stitch_success': False
}

class AdvancedProgressHook:
    def __init__(self):
        self.current_video = ""
        self.start_time = time.time()
    
    def __call__(self, d):
        global download_status
        
        if d['status'] == 'downloading':
            download_status['current_file'] = os.path.basename(d.get('filename', ''))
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
        
        elif d['status'] == 'finished':
            download_status['progress'] = "Processing..."

def create_safe_cookies():
    """Create a basic cookies.txt file for YouTube access"""
    cookies_content = """# Netscape HTTP Cookie File
.youtube.com	TRUE	/	FALSE	0	CONSENT	YES+cb
.youtube.com	TRUE	/	FALSE	0	VISITOR_INFO1_LIVE	
.youtube.com	TRUE	/	FALSE	0	YSC	
youtube.com	FALSE	/	FALSE	0	GPS	1
.youtube.com	TRUE	/	FALSE	0	PREF	f1=50000000
"""
    cookies_file = "cookies.txt"
    with open(cookies_file, "w") as f:
        f.write(cookies_content)
    return cookies_file

def sanitize_filename(filename):
    """Sanitize filename for filesystem"""
    # Remove invalid characters
    filename = re.sub(r'[<>:"/\\|?*]', '', filename)
    # Replace spaces with underscores if needed
    filename = filename.replace(':', '-')
    return filename

def get_video_info(url):
    """Get comprehensive video information without downloading"""
    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'extract_flat': False,
        'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    }
    
    # Add cookies
    cookies_file = create_safe_cookies()
    ydl_opts['cookiefile'] = cookies_file
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            
            # Handle playlist
            if 'entries' in info:
                entries = []
                for entry in (info['entries'] or [])[:20]:  # Limit to first 20 for preview
                    if entry:
                        entries.append({
                            'title': entry.get('title', 'Unknown'),
                            'duration': entry.get('duration', 0),
                            'id': entry.get('id', ''),
                            'uploader': entry.get('uploader', 'Unknown')
                        })
                
                return {
                    'type': 'playlist',
                    'title': info.get('title', 'Unknown Playlist'),
                    'video_count': len(info.get('entries', [])),
                    'uploader': info.get('uploader', 'Unknown'),
                    'description': info.get('description', '')[:500] + '...' if info.get('description') else '',
                    'entries': entries,
                    'webpage_url': info.get('webpage_url', url)
                }
            else:
                # Single video
                formats = []
                for f in info.get('formats', []):
                    if f.get('format_id'):
                        formats.append({
                            'format_id': f.get('format_id', ''),
                            'ext': f.get('ext', ''),
                            'resolution': f.get('resolution', 'audio only' if f.get('vcodec') == 'none' else 'unknown'),
                            'filesize': f.get('filesize', 0),
                            'fps': f.get('fps'),
                            'vcodec': f.get('vcodec'),
                            'acodec': f.get('acodec'),
                            'vbr': f.get('vbr'),
                            'abr': f.get('abr')
                        })
                
                return {
                    'type': 'video',
                    'title': info.get('title', 'Unknown'),
                    'duration': info.get('duration', 0),
                    'uploader': info.get('uploader', 'Unknown'),
                    'view_count': info.get('view_count', 0),
                    'upload_date': info.get('upload_date', 'Unknown'),
                    'description': info.get('description', '')[:500] + '...' if info.get('description') else '',
                    'thumbnail': info.get('thumbnail', ''),
                    'formats': formats[:15],  # Limit formats for performance
                    'tags': info.get('tags', [])[:10],  # First 10 tags
                    'categories': info.get('categories', []),
                    'webpage_url': info.get('webpage_url', url)
                }
                
    except Exception as e:
        logger.error(f"Error getting video info: {e}")
        return {'error': str(e)}

def stitch_videos_with_ffmpeg(input_folder, output_file):
    """Advanced video stitching with FFmpeg"""
    try:
        input_path = Path(input_folder)
        video_files = sorted([
            f for f in input_path.glob('*') 
            if f.suffix.lower() in ['.mp4', '.mkv', '.webm', '.avi', '.mov']
        ])
        
        if len(video_files) < 2:
            logger.warning(f"Not enough videos to stitch: {len(video_files)} found")
            return False, "Need at least 2 videos for stitching"
        
        logger.info(f"Found {len(video_files)} videos to stitch")
        
        # Create concat file
        list_file_path = input_path / 'video_list.txt'
        
        with open(list_file_path, 'w', encoding='utf-8') as list_file:
            for video in video_files:
                video_path = os.path.abspath(video)
                # Escape single quotes and backslashes for FFmpeg
                escaped_path = video_path.replace('\\', '/').replace("'", "'\"'\"'")
                list_file.write(f"file '{escaped_path}'\n")
        
        # Ensure output directory exists
        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # FFmpeg command with better options
        ffmpeg_command = [
            'ffmpeg',
            '-f', 'concat',
            '-safe', '0',
            '-i', str(list_file_path),
            '-c', 'copy',
            '-avoid_negative_ts', 'make_zero',
            '-fflags', '+genpts',
            str(output_file),
            '-y'  # Overwrite output file
        ]
        
        logger.info("Starting FFmpeg stitching process...")
        result = subprocess.run(
            ffmpeg_command, 
            check=True, 
            capture_output=True, 
            text=True,
            timeout=1800  # 30 minute timeout
        )
        
        # Clean up
        if list_file_path.exists():
            list_file_path.unlink()
        
        logger.info(f"Successfully stitched {len(video_files)} videos into {output_file}")
        return True, f"Successfully stitched {len(video_files)} videos"
        
    except subprocess.TimeoutExpired:
        return False, "FFmpeg operation timed out"
    except subprocess.CalledProcessError as e:
        error_msg = e.stderr if e.stderr else str(e)
        logger.error(f"FFmpeg error: {error_msg}")
        return False, f"FFmpeg error: {error_msg}"
    except FileNotFoundError:
        return False, "FFmpeg not found. Please install FFmpeg to use video stitching."
    except Exception as e:
        logger.error(f"Unexpected stitching error: {e}")
        return False, f"Unexpected error: {str(e)}"

def download_videos(urls, output_folder, options):
    """Advanced video downloading with comprehensive options"""
    global download_status
    
    try:
        output_path = Path(output_folder)
        output_path.mkdir(parents=True, exist_ok=True)
        
        download_status.update({
            'total_videos': len(urls),
            'completed_videos': 0,
            'start_time': datetime.now(),
            'stitching_enabled': options.get('enable_stitching', False),
            'stitch_success': False
        })
        
        # Build comprehensive yt-dlp options
        ydl_opts = {
            'outtmpl': str(output_path / options.get('filename_template', '%(title)s.%(ext)s')),
            'ignoreerrors': True,
            'progress_hooks': [AdvancedProgressHook()],
            'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'extract_flat': False,
            'no_color': True,
        }
        
        # Add cookies
        cookies_file = create_safe_cookies()
        ydl_opts['cookiefile'] = cookies_file
        
        # Format selection - always video since we removed audio-only option
        quality = options.get('quality', 'best')
        
        # Video format selection
        if quality == 'best':
            ydl_opts['format'] = 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best'
        elif quality == 'worst':
            ydl_opts['format'] = 'worst[ext=mp4]/worst'
        elif quality.endswith('p'):
            height = quality[:-1]
            ydl_opts['format'] = f'bestvideo[height<={height}][ext=mp4]+bestaudio[ext=m4a]/best[height<={height}][ext=mp4]/best'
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
        
        # Playlist options
        if options.get('max_videos'):
            ydl_opts['playlistend'] = int(options['max_videos'])
        
        # Age limit
        if options.get('age_limit'):
            ydl_opts['age_limit'] = int(options['age_limit'])
        
        # Download videos
        failed_urls = []
        playlist_title = None
        
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            for i, url in enumerate(urls):
                if not download_status['active']:
                    break
                
                download_status['current_video'] = f"Video {i+1}/{len(urls)}"
                download_status['progress'] = f"Starting download {i+1}/{len(urls)}"
                
                try:
                    # Get info first to extract playlist title if available
                    if not playlist_title:
                        info = ydl.extract_info(url, download=False)
                        if 'entries' in info:
                            playlist_title = info.get('title', 'Unknown Playlist')
                        else:
                            playlist_title = info.get('title', 'Single Video')
                        download_status['playlist_title'] = playlist_title
                    
                    # Download
                    ydl.download([url])
                    download_status['completed_videos'] += 1
                    
                except Exception as e:
                    logger.error(f"Error downloading {url}: {e}")
                    failed_urls.append(url)
        
        download_status['progress'] = "Download complete!"
        
        # Handle video stitching if enabled
        if (download_status['stitching_enabled'] and 
            download_status['completed_videos'] > 1 and 
            download_status['active']):
            
            download_status['progress'] = "Stitching videos..."
            
            # Create stitched output file
            episodes_folder = Path("episodes")
            episodes_folder.mkdir(exist_ok=True)
            
            safe_title = sanitize_filename(playlist_title or "stitched_video")
            output_file = episodes_folder / f"{safe_title}.mp4"
            
            stitch_success, stitch_message = stitch_videos_with_ffmpeg(output_path, output_file)
            
            download_status['stitch_success'] = stitch_success
            
            if stitch_success:
                download_status['progress'] = "Complete with stitching!"
                logger.info(f"Videos stitched successfully: {output_file}")
                
                # Optionally clean up individual files
                if not options.get('keep_individual_files', True):
                    for video_file in output_path.glob('*.mp4'):
                        video_file.unlink()
                    logger.info("Individual video files cleaned up")
            else:
                download_status['progress'] = f"Complete (stitching failed: {stitch_message})"
                logger.warning(f"Stitching failed: {stitch_message}")
        else:
            if download_status['stitching_enabled'] and download_status['completed_videos'] <= 1:
                download_status['progress'] = "Complete (insufficient videos for stitching)"
            else:
                download_status['progress'] = "Complete!"
        
        # Summary
        total_time = (datetime.now() - download_status['start_time']).total_seconds()
        logger.info(f"Download completed: {download_status['completed_videos']}/{len(urls)} successful in {total_time:.1f}s")
        
        if failed_urls:
            logger.warning(f"Failed URLs: {failed_urls}")
        
    except Exception as e:
        logger.error(f"Download error: {e}")
        download_status['error'] = str(e)
    finally:
        download_status['active'] = False

@app.route('/')
def index():
    """Serve the main frontend"""
    return send_from_directory('.', 'youtube_downloader_frontend.html')

@app.route('/download', methods=['POST'])
def start_download():
    """Start download process"""
    global download_status
    
    if download_status['active']:
        return jsonify({'success': False, 'error': 'Download already in progress'})
    
    data = request.json
    urls = data.get('urls', [])
    folder = data.get('folder', 'downloads')
    options = data.get('options', {})
    
    if not urls:
        return jsonify({'success': False, 'error': 'No URLs provided'})
    
    # Validate URLs
    invalid_urls = []
    for url in urls:
        if not (url.startswith('http') or url.startswith('ytsearch')):
            invalid_urls.append(url)
    
    if invalid_urls:
        return jsonify({
            'success': False, 
            'error': f'Invalid URLs: {", ".join(invalid_urls)}'
        })
    
    # Reset status
    download_status = {
        'active': True,
        'progress': 'Starting...',
        'current_video': '',
        'total_videos': 0,
        'completed_videos': 0,
        'error': None,
        'current_file': '',
        'download_speed': '',
        'eta': '',
        'start_time': None,
        'playlist_title': '',
        'stitching_enabled': options.get('enable_stitching', False),
        'stitch_success': False
    }
    
    # Start download in background thread
    thread = threading.Thread(target=download_videos, args=(urls, folder, options))
    thread.daemon = True
    thread.start()
    
    return jsonify({'success': True})

@app.route('/stop', methods=['POST'])
def stop_download():
    """Stop current download"""
    global download_status
    download_status['active'] = False
    return jsonify({'success': True})

@app.route('/status')
def get_status():
    """Get current download status"""
    return jsonify(download_status)

@app.route('/video-info', methods=['POST'])
def video_info():
    """Get video/playlist information"""
    data = request.json
    url = data.get('url', '')
    
    if not url:
        return jsonify({'error': 'No URL provided'})
    
    info = get_video_info(url)
    return jsonify(info)

@app.route('/files')
def list_files():
    """List downloaded files with comprehensive metadata"""
    files = []
    downloads_dir = Path('downloads')
    episodes_dir = Path('episodes')
    
    # Scan downloads directory
    for root_dir in [downloads_dir, episodes_dir]:
        if root_dir.exists():
            for file_path in root_dir.rglob('*'):
                if file_path.is_file():
                    try:
                        stat = file_path.stat()
                        size = stat.st_size
                        modified = stat.st_mtime
                        
                        # Format size
                        if size > 1024 * 1024 * 1024:
                            size_str = f'{size / (1024*1024*1024):.1f} GB'
                        elif size > 1024 * 1024:
                            size_str = f'{size / (1024*1024):.1f} MB'
                        elif size > 1024:
                            size_str = f'{size / 1024:.1f} KB'
                        else:
                            size_str = f'{size} B'
                        
                        # Determine file type
                        ext = file_path.suffix.lower()
                        if ext in ['.mp4', '.mkv', '.webm', '.avi', '.mov']:
                            file_type = 'video'
                        elif ext in ['.mp3', '.m4a', '.wav', '.flac']:
                            file_type = 'audio'
                        elif ext in ['.jpg', '.jpeg', '.png', '.webp']:
                            file_type = 'image'
                        elif ext in ['.json']:
                            file_type = 'metadata'
                        elif ext in ['.vtt', '.srt']:
                            file_type = 'subtitle'
                        else:
                            file_type = 'other'
                        
                        files.append({
                            'name': file_path.name,
                            'path': str(file_path),
                            'size': size_str,
                            'size_bytes': size,
                            'modified': time.ctime(modified),
                            'modified_timestamp': modified,
                            'type': file_type,
                            'folder': str(file_path.parent.relative_to(Path('.'))),
                            'extension': ext
                        })
                    except Exception as e:
                        logger.error(f"Error processing file {file_path}: {e}")
    
    # Sort by modification time (newest first)
    files.sort(key=lambda x: x['modified_timestamp'], reverse=True)
    
    return jsonify({'files': files})

@app.route('/download-file/<path:filepath>')
def download_file(filepath):
    """Download a specific file"""
    try:
        file_path = Path(filepath)
        if not file_path.exists():
            return "File not found", 404
        
        return send_file(
            file_path, 
            as_attachment=True,
            download_name=file_path.name
        )
    except Exception as e:
        logger.error(f"Error serving file {filepath}: {e}")
        return "Error serving file", 500

@app.route('/directories')
def list_directories():
    """List available directories for download"""
    try:
        base_path = Path('.')
        directories = []
        
        # Add common directories
        common_dirs = ['downloads', 'episodes', 'videos', 'music', 'Documents', 'Desktop']
        
        for dir_name in common_dirs:
            dir_path = base_path / dir_name
            if dir_path.exists() and dir_path.is_dir():
                directories.append({
                    'name': dir_name,
                    'path': str(dir_path),
                    'exists': True
                })
            else:
                directories.append({
                    'name': dir_name,
                    'path': str(dir_path),
                    'exists': False
                })
        
        # Add any existing directories in current path
        for item in base_path.iterdir():
            if item.is_dir() and item.name not in common_dirs and not item.name.startswith('.'):
                directories.append({
                    'name': item.name,
                    'path': str(item),
                    'exists': True
                })
        
        return jsonify({'directories': directories})
        
    except Exception as e:
        return jsonify({'error': str(e)})

@app.route('/create-directory', methods=['POST'])
def create_directory():
    """Create a new directory"""
    try:
        data = request.json
        dir_name = data.get('name', '').strip()
        
        if not dir_name:
            return jsonify({'success': False, 'error': 'Directory name required'})
        
        # Sanitize directory name
        dir_name = re.sub(r'[<>:"/\\|?*]', '', dir_name)
        
        if not dir_name:
            return jsonify({'success': False, 'error': 'Invalid directory name'})
        
        dir_path = Path(dir_name)
        dir_path.mkdir(parents=True, exist_ok=True)
        
        return jsonify({
            'success': True, 
            'path': str(dir_path),
            'message': f'Directory "{dir_name}" created successfully'
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/system-info')
def system_info():
    """Get system information and requirements"""
    try:
        # Check FFmpeg
        try:
            result = subprocess.run(['ffmpeg', '-version'], capture_output=True, text=True)
            ffmpeg_available = True
            ffmpeg_version = result.stdout.split('\n')[0] if result.stdout else 'Unknown version'
        except FileNotFoundError:
            ffmpeg_available = False
            ffmpeg_version = 'Not installed'
        
        # Check yt-dlp
        try:
            import yt_dlp
            ytdlp_version = yt_dlp.version.__version__
        except ImportError:
            ytdlp_version = 'Not available'
        
        # Disk space
        downloads_path = Path('downloads')
        if downloads_path.exists():
            total, used, free = shutil.disk_usage(downloads_path)
            disk_info = {
                'total': f'{total // (1024**3)} GB',
                'used': f'{used // (1024**3)} GB',
                'free': f'{free // (1024**3)} GB'
            }
        else:
            disk_info = {'error': 'Downloads directory not found'}
        
        return jsonify({
            'ffmpeg': {
                'available': ffmpeg_available,
                'version': ffmpeg_version
            },
            'yt_dlp': {
                'version': ytdlp_version
            },
            'disk_space': disk_info,
            'python_version': f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
        })
        
    except Exception as e:
        return jsonify({'error': str(e)})

if __name__ == '__main__':
    # Create necessary directories
    Path('downloads').mkdir(exist_ok=True)
    Path('episodes').mkdir(exist_ok=True)
    
    print("🚀 Starting YouTube Downloader Pro Backend...")
    print("📱 Frontend will be available at http://localhost:5000")
    print("🔧 Features: Advanced downloading, optional stitching, file management")
    print("⚡ API endpoints: /download, /video-info, /files, /status")
    
    app.run(debug=True, host='0.0.0.0', port=5000, threaded=True)