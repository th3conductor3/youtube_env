#!/usr/bin/env python3
"""
Simple YouTube Download Functions
Isolated core functionality for downloading individual videos and playlists.
"""

import os
import yt_dlp
import subprocess
from pathlib import Path
import time
import random


def create_basic_cookies(cookies_file="cookies.txt"):
    """Create a basic cookies.txt file for YouTube access"""
    cookies_content = """# Netscape HTTP Cookie File
.youtube.com	TRUE	/	FALSE	0	CONSENT	YES+cb
.youtube.com	TRUE	/	FALSE	0	VISITOR_INFO1_LIVE	
.youtube.com	TRUE	/	FALSE	0	YSC	
youtube.com	FALSE	/	FALSE	0	GPS	1
.youtube.com	TRUE	/	FALSE	0	PREF	f1=50000000
"""
    with open(cookies_file, "w") as f:
        f.write(cookies_content)
    return cookies_file


def download_single_video(video_url, output_folder="downloads", quality="best", 
                         use_cookies=True, custom_filename=None):
    """
    Download a single YouTube video
    
    Args:
        video_url (str): YouTube video URL
        output_folder (str): Output directory
        quality (str): Video quality ('best', 'worst', '720p', '480p', etc.)
        use_cookies (bool): Whether to use cookies for access
        custom_filename (str): Custom filename template (optional)
    
    Returns:
        dict: Download result with success status and info
    """
    print(f"🎬 Downloading video: {video_url}")
    
    # Create output folder
    output_path = Path(output_folder)
    output_path.mkdir(parents=True, exist_ok=True)
    
    # Setup yt-dlp options
    if quality == "best":
        format_str = 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best'
    elif quality == "worst":
        format_str = 'worst[ext=mp4]/worst'
    elif quality.endswith('p'):
        height = quality[:-1]
        format_str = f'bestvideo[height<={height}][ext=mp4]+bestaudio[ext=m4a]/best[height<={height}][ext=mp4]'
    else:
        format_str = quality
    
    filename_template = custom_filename or '%(title)s.%(ext)s'
    
    ydl_opts = {
        'format': format_str,
        'outtmpl': str(output_path / filename_template),
        'ignoreerrors': True,
        'writeinfojson': True,
        'writesubtitles': True,
        'writeautomaticsub': True,
        'subtitleslangs': ['en', 'en-US'],
        'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    }
    
    # Add cookies if requested
    if use_cookies:
        cookies_file = create_basic_cookies()
        ydl_opts['cookiefile'] = cookies_file
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            # Get video info first
            info = ydl.extract_info(video_url, download=False)
            title = info.get('title', 'Unknown')
            duration = info.get('duration', 0)
            uploader = info.get('uploader', 'Unknown')
            
            print(f"📺 Title: {title}")
            print(f"👤 Uploader: {uploader}")
            print(f"⏱️  Duration: {duration} seconds")
            
            # Download the video
            ydl.download([video_url])
            print(f"✅ Successfully downloaded: {title}")
            
            return {
                'success': True,
                'title': title,
                'uploader': uploader,
                'duration': duration,
                'output_folder': str(output_path)
            }
            
    except Exception as e:
        print(f"❌ Error downloading video: {e}")
        return {
            'success': False,
            'error': str(e)
        }


def get_playlist_info(playlist_url, use_cookies=True):
    """
    Get information about a YouTube playlist without downloading
    
    Args:
        playlist_url (str): YouTube playlist URL
        use_cookies (bool): Whether to use cookies for access
    
    Returns:
        dict: Playlist information or None if failed
    """
    print(f"📋 Getting playlist info: {playlist_url}")
    
    ydl_opts = {
        'quiet': True,
        'extract_flat': True,
        'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    }
    
    if use_cookies:
        cookies_file = create_basic_cookies()
        ydl_opts['cookiefile'] = cookies_file
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            playlist_info = ydl.extract_info(playlist_url, download=False)
            
            return {
                'title': playlist_info.get('title', 'Unknown Playlist'),
                'uploader': playlist_info.get('uploader', 'Unknown'),
                'video_count': len(playlist_info.get('entries', [])),
                'entries': playlist_info.get('entries', []),
                'playlist_id': playlist_info.get('id', ''),
                'description': playlist_info.get('description', '')
            }
            
    except Exception as e:
        print(f"❌ Error getting playlist info: {e}")
        return None


def download_playlist_videos(playlist_url, output_folder="downloads", quality="best", 
                           use_cookies=True, max_videos=None, start_index=0, 
                           delay_range=(1, 3)):
    """
    Download all videos from a YouTube playlist
    
    Args:
        playlist_url (str): YouTube playlist URL
        output_folder (str): Output directory
        quality (str): Video quality
        use_cookies (bool): Whether to use cookies
        max_videos (int): Maximum number of videos to download (None for all)
        start_index (int): Starting index (0-based)
        delay_range (tuple): Range for random delays between downloads
    
    Returns:
        dict: Download results
    """
    print(f"📋 Downloading playlist: {playlist_url}")
    
    # Get playlist info
    playlist_info = get_playlist_info(playlist_url, use_cookies)
    if not playlist_info:
        return {'success': False, 'error': 'Could not get playlist info'}
    
    title = playlist_info['title']
    entries = playlist_info['entries']
    
    print(f"📋 Playlist: {title}")
    print(f"📊 Total videos: {len(entries)}")
    
    # Apply filters
    if start_index > 0:
        entries = entries[start_index:]
        print(f"📥 Starting from video {start_index + 1}")
        
    if max_videos:
        entries = entries[:max_videos]
        print(f"📥 Downloading {len(entries)} videos")
    
    # Create playlist folder
    safe_title = "".join([c if c.isalnum() or c in " -_" else "_" for c in title])
    playlist_folder = Path(output_folder) / safe_title
    playlist_folder.mkdir(parents=True, exist_ok=True)
    
    # Setup yt-dlp options for playlist
    if quality == "best":
        format_str = 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best'
    elif quality == "worst":
        format_str = 'worst[ext=mp4]/worst'
    elif quality.endswith('p'):
        height = quality[:-1]
        format_str = f'bestvideo[height<={height}][ext=mp4]+bestaudio[ext=m4a]/best[height<={height}][ext=mp4]'
    else:
        format_str = quality
    
    ydl_opts = {
        'format': format_str,
        'outtmpl': str(playlist_folder / '%(title)s.%(ext)s'),
        'ignoreerrors': True,
        'writeinfojson': True,
        'writesubtitles': True,
        'writeautomaticsub': True,
        'subtitleslangs': ['en', 'en-US'],
        'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    }
    
    if use_cookies:
        cookies_file = create_basic_cookies()
        ydl_opts['cookiefile'] = cookies_file
    
    # Download videos
    success_count = 0
    failed_videos = []
    
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        for i, entry in enumerate(entries, 1):
            video_url = f"https://www.youtube.com/watch?v={entry['id']}"
            video_title = entry.get('title', f'Video {i}')
            
            print(f"\n📹 [{i}/{len(entries)}] Downloading: {video_title}")
            
            try:
                ydl.download([video_url])
                success_count += 1
                print(f"✅ Success: {video_title}")
                
            except Exception as e:
                failed_videos.append({
                    'title': video_title, 
                    'url': video_url, 
                    'error': str(e)
                })
                print(f"❌ Failed: {video_title} - {e}")
            
            # Add delay between downloads
            if i < len(entries):  # Don't delay after last video
                delay = random.uniform(delay_range[0], delay_range[1])
                time.sleep(delay)
    
    print(f"\n🎉 Playlist download complete!")
    print(f"✅ Successfully downloaded: {success_count}/{len(entries)} videos")
    
    if failed_videos:
        print(f"❌ Failed downloads: {len(failed_videos)}")
        for failed in failed_videos:
            print(f"   - {failed['title']}")
    
    return {
        'success': True,
        'playlist_title': title,
        'total_videos': len(entries),
        'downloaded': success_count,
        'failed': len(failed_videos),
        'failed_videos': failed_videos,
        'output_folder': str(playlist_folder)
    }


def stitch_videos_with_ffmpeg(input_folder, output_file, file_pattern="*.mp4"):
    """
    Stitch videos together using FFmpeg
    
    Args:
        input_folder (str): Folder containing videos to stitch
        output_file (str): Output file path
        file_pattern (str): Pattern to match video files
    
    Returns:
        bool: Success status
    """
    print(f"🧩 Stitching videos from {input_folder}")
    
    input_path = Path(input_folder)
    video_files = sorted(list(input_path.glob(file_pattern)))
    
    if len(video_files) <= 1:
        print("⚠️  Not enough videos to stitch (need at least 2)")
        return False
    
    print(f"📁 Found {len(video_files)} video files to stitch")
    
    # Create a list file for ffmpeg
    list_file_path = input_path / 'video_list.txt'
    
    with open(list_file_path, 'w') as list_file:
        for video in video_files:
            video_path = os.path.abspath(video)
            # Escape single quotes for ffmpeg
            escaped_path = video_path.replace("'", "'\"'\"'")
            list_file.write(f"file '{escaped_path}'\n")
    
    # FFmpeg command
    ffmpeg_command = [
        'ffmpeg', '-f', 'concat', '-safe', '0', '-i', str(list_file_path),
        '-c', 'copy', '-avoid_negative_ts', 'make_zero', output_file, '-y'
    ]
    
    try:
        print("🔧 Running FFmpeg...")
        result = subprocess.run(ffmpeg_command, check=True, capture_output=True, text=True)
        print(f"✅ Successfully stitched videos into {output_file}")
        
        # Clean up list file
        list_file_path.unlink()
        return True
        
    except subprocess.CalledProcessError as e:
        print(f"❌ Error stitching videos: {e}")
        print(f"FFmpeg stderr: {e.stderr}")
        return False
    except FileNotFoundError:
        print("❌ FFmpeg not found. Please install FFmpeg to use video stitching.")
        return False


def download_and_stitch_playlist(playlist_url, output_folder="downloads", 
                                episodes_folder="episodes", quality="best",
                                use_cookies=True, max_videos=None, 
                                keep_individual_files=False, enable_stitching=True):
    """
    Download playlist and optionally stitch all videos into a single file
    
    Args:
        playlist_url (str): YouTube playlist URL
        output_folder (str): Temporary folder for individual videos
        episodes_folder (str): Folder for final stitched videos
        quality (str): Video quality
        use_cookies (bool): Whether to use cookies
        max_videos (int): Maximum videos to download
        keep_individual_files (bool): Whether to keep individual video files
        enable_stitching (bool): Whether to stitch videos together (requires FFmpeg)
    
    Returns:
        dict: Complete results including stitched file path if stitching enabled
    """
    # Download playlist
    result = download_playlist_videos(
        playlist_url, output_folder, quality, use_cookies, max_videos
    )
    
    if not result['success']:
        return result
    
    playlist_folder = Path(result['output_folder'])
    playlist_title = result['playlist_title']
    
    # Sanitize title for filename
    safe_title = "".join([c if c.isalnum() or c in " -_" else "_" for c in playlist_title])
    
    # Initialize stitching result
    result['stitch_success'] = False
    result['stitching_enabled'] = enable_stitching
    
    if enable_stitching:
        print("🧩 Stitching is enabled, attempting to combine videos...")
        
        # Create episodes folder
        episodes_path = Path(episodes_folder)
        episodes_path.mkdir(exist_ok=True)
        
        # Stitch videos
        output_file = episodes_path / f"{safe_title}.mp4"
        stitch_success = stitch_videos_with_ffmpeg(playlist_folder, str(output_file))
        
        if stitch_success:
            result['stitched_file'] = str(output_file)
            result['stitch_success'] = True
            print(f"🎬 Final episode saved: {output_file}")
            
            # Optionally clean up individual files
            if not keep_individual_files:
                print("🧹 Cleaning up individual video files...")
                for video_file in playlist_folder.glob('*.mp4'):
                    video_file.unlink()
                # Remove empty folder if all videos were deleted
                if not any(playlist_folder.iterdir()):
                    playlist_folder.rmdir()
                print("✅ Cleanup complete")
        else:
            print("⚠️  Video stitching failed. Individual videos are still available.")
    else:
        print("ℹ️  Video stitching is disabled. Videos saved as individual files.")
        print(f"📁 Videos saved in: {playlist_folder}")
    
    return result


# Example usage functions
def example_single_video():
    """Example of downloading a single video"""
    video_url = input("Enter YouTube video URL: ")
    
    result = download_single_video(
        video_url,
        output_folder="downloads/single_videos",
        quality="720p"
    )
    
    if result['success']:
        print(f"✅ Downloaded: {result['title']}")
    else:
        print(f"❌ Failed: {result['error']}")


def example_playlist():
    """Example of downloading a playlist"""
    playlist_url = input("Enter YouTube playlist URL: ")
    
    # First, show playlist info
    info = get_playlist_info(playlist_url)
    if info:
        print(f"\nPlaylist: {info['title']}")
        print(f"Videos: {info['video_count']}")
        print(f"Uploader: {info['uploader']}")
        
        if input("Download this playlist? (y/n): ").lower().startswith('y'):
            max_vids = input("Max videos to download (Enter for all): ")
            max_videos = int(max_vids) if max_vids.strip() else None
            
            result = download_playlist_videos(
                playlist_url,
                output_folder="downloads/playlists",
                max_videos=max_videos
            )
            
            if result['success']:
                print(f"✅ Downloaded {result['downloaded']} videos")
                
                if input("Stitch into single file? (y/n, requires FFmpeg): ").lower().startswith('y'):
                    stitch_result = stitch_videos_with_ffmpeg(
                        result['output_folder'],
                        f"episodes/{result['playlist_title']}.mp4"
                    )
                    if stitch_result:
                        print("✅ Videos stitched successfully!")
                    else:
                        print("⚠️  Stitching failed. Check if FFmpeg is installed and try again.")


def example_playlist_with_stitching():
    """Example of downloading and optionally stitching a playlist"""
    playlist_url = input("Enter YouTube playlist URL: ")
    
    enable_stitching = input("Enable video stitching? (y/n, requires FFmpeg): ").lower().startswith('y')
    
    if enable_stitching:
        print("ℹ️  Note: FFmpeg must be installed for video stitching to work.")
    
    result = download_and_stitch_playlist(
        playlist_url,
        quality="720p",
        max_videos=5,  # Limit for testing
        keep_individual_files=False,
        enable_stitching=enable_stitching
    )
    
    if result['success']:
        print(f"✅ Complete! Downloaded {result['downloaded']} videos")
        if result.get('stitch_success'):
            print(f"🎬 Stitched episode: {result['stitched_file']}")
        elif result.get('stitching_enabled'):
            print("⚠️  Stitching was enabled but failed. Check if FFmpeg is installed.")
        else:
            print("ℹ️  Individual video files are available in the download folder.")


if __name__ == "__main__":
    print("🎬 YouTube Download Functions Demo")
    print("1. Download single video")
    print("2. Download playlist (individual files)")
    print("3. Download playlist with optional stitching")
    
    choice = input("Choose option (1-3): ")
    
    if choice == "1":
        example_single_video()
    elif choice == "2":
        example_playlist()
    elif choice == "3":
        example_playlist_with_stitching()
    else:
        print("❌ Invalid choice")