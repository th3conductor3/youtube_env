#!/usr/bin/env python3
"""
Enhanced YouTube Downloader CLI
A command-line tool for downloading YouTube videos with various options.
"""

import os
import sys
import argparse
import json
from pathlib import Path
import yt_dlp
from urllib.parse import urlparse, parse_qs


class YouTubeDownloader:
    def __init__(self, output_dir="downloads", quality="best", audio_only=False):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.quality = quality
        self.audio_only = audio_only
        
    def get_video_info(self, url):
        """Get video information without downloading"""
        ydl_opts = {
            'quiet': True,
            'no_warnings': True,
        }
        
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            try:
                info = ydl.extract_info(url, download=False)
                return {
                    'title': info.get('title', 'Unknown'),
                    'duration': info.get('duration', 0),
                    'uploader': info.get('uploader', 'Unknown'),
                    'view_count': info.get('view_count', 0),
                    'upload_date': info.get('upload_date', 'Unknown'),
                    'description': info.get('description', '')[:200] + '...' if info.get('description') else '',
                }
            except Exception as e:
                return {'error': str(e)}
    
    def download_video(self, url, custom_name=None):
        """Download a single video"""
        print(f"\n🎬 Downloading: {url}")
        
        # Get video info first
        info = self.get_video_info(url)
        if 'error' in info:
            print(f"❌ Error getting video info: {info['error']}")
            return False
            
        print(f"📺 Title: {info['title']}")
        print(f"👤 Uploader: {info['uploader']}")
        print(f"⏱️  Duration: {info['duration']} seconds")
        
        # Set up download options
        if self.audio_only:
            format_selector = 'bestaudio/best'
            outtmpl = str(self.output_dir / (custom_name or '%(title)s.%(ext)s'))
        else:
            if self.quality == "best":
                format_selector = 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best'
            elif self.quality == "worst":
                format_selector = 'worst[ext=mp4]/worst'
            elif self.quality == "720p":
                format_selector = 'bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[height<=720][ext=mp4]'
            elif self.quality == "480p":
                format_selector = 'bestvideo[height<=480][ext=mp4]+bestaudio[ext=m4a]/best[height<=480][ext=mp4]'
            else:
                format_selector = 'best'
            
            outtmpl = str(self.output_dir / (custom_name or '%(title)s.%(ext)s'))
        
        ydl_opts = {
            'format': format_selector,
            'outtmpl': outtmpl,
            'writeinfojson': True,  # Save metadata
            'writesubtitles': True,  # Download subtitles if available
            'writeautomaticsub': True,  # Download auto-generated subtitles
            'subtitleslangs': ['en', 'en-US'],  # Preferred subtitle languages
            'ignoreerrors': True,
        }
        
        # Add audio-specific options
        if self.audio_only:
            ydl_opts.update({
                'postprocessors': [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'mp3',
                    'preferredquality': '192',
                }],
            })
        
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
            print(f"✅ Successfully downloaded!")
            return True
        except Exception as e:
            print(f"❌ Error downloading: {e}")
            return False
    
    def download_playlist(self, url, max_videos=None):
        """Download a playlist"""
        print(f"\n📋 Downloading playlist: {url}")
        
        ydl_opts = {
            'quiet': True,
            'extract_flat': True,
        }
        
        # Get playlist info
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            try:
                playlist_info = ydl.extract_info(url, download=False)
                title = playlist_info.get('title', 'Unknown Playlist')
                entries = playlist_info.get('entries', [])
                
                print(f"📋 Playlist: {title}")
                print(f"📊 Total videos: {len(entries)}")
                
                if max_videos:
                    entries = entries[:max_videos]
                    print(f"📥 Downloading first {max_videos} videos")
                
                # Create playlist subdirectory
                playlist_dir = self.output_dir / self.sanitize_filename(title)
                playlist_dir.mkdir(parents=True, exist_ok=True)
                
                # Update output directory for this playlist
                original_dir = self.output_dir
                self.output_dir = playlist_dir
                
                success_count = 0
                for i, entry in enumerate(entries, 1):
                    video_url = f"https://www.youtube.com/watch?v={entry['id']}"
                    print(f"\n📹 [{i}/{len(entries)}] {entry.get('title', 'Unknown')}")
                    
                    if self.download_video(video_url):
                        success_count += 1
                
                # Restore original output directory
                self.output_dir = original_dir
                
                print(f"\n🎉 Playlist download complete!")
                print(f"✅ Successfully downloaded: {success_count}/{len(entries)} videos")
                return True
                
            except Exception as e:
                print(f"❌ Error downloading playlist: {e}")
                return False
    
    def search_and_download(self, query, max_results=5):
        """Search YouTube and download top results"""
        print(f"\n🔍 Searching for: {query}")
        
        search_url = f"ytsearch{max_results}:{query}"
        
        ydl_opts = {
            'quiet': True,
            'extract_flat': True,
        }
        
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            try:
                search_results = ydl.extract_info(search_url, download=False)
                entries = search_results.get('entries', [])
                
                if not entries:
                    print("❌ No results found")
                    return False
                
                print(f"🔍 Found {len(entries)} results:")
                for i, entry in enumerate(entries, 1):
                    print(f"{i}. {entry.get('title', 'Unknown')}")
                
                # Download all results
                success_count = 0
                for i, entry in enumerate(entries, 1):
                    video_url = f"https://www.youtube.com/watch?v={entry['id']}"
                    print(f"\n📹 [{i}/{len(entries)}] Downloading...")
                    
                    if self.download_video(video_url):
                        success_count += 1
                
                print(f"\n🎉 Search download complete!")
                print(f"✅ Successfully downloaded: {success_count}/{len(entries)} videos")
                return True
                
            except Exception as e:
                print(f"❌ Error searching: {e}")
                return False
    
    @staticmethod
    def sanitize_filename(filename):
        """Sanitize filename for filesystem"""
        import re
        # Remove invalid characters
        filename = re.sub(r'[<>:"/\\|?*]', '', filename)
        # Replace spaces with underscores
        filename = filename.replace(' ', '_')
        return filename


def main():
    parser = argparse.ArgumentParser(description='Enhanced YouTube Downloader')
    parser.add_argument('url', nargs='?', help='YouTube URL to download')
    parser.add_argument('-o', '--output', default='downloads', help='Output directory (default: downloads)')
    parser.add_argument('-q', '--quality', choices=['best', 'worst', '720p', '480p'], 
                       default='best', help='Video quality (default: best)')
    parser.add_argument('-a', '--audio-only', action='store_true', help='Download audio only (MP3)')
    parser.add_argument('-p', '--playlist', action='store_true', help='Download entire playlist')
    parser.add_argument('-s', '--search', help='Search YouTube and download results')
    parser.add_argument('-n', '--max-videos', type=int, help='Maximum number of videos to download')
    parser.add_argument('-i', '--info', action='store_true', help='Show video info without downloading')
    parser.add_argument('--list-formats', action='store_true', help='List available formats for a video')
    
    args = parser.parse_args()
    
    # Interactive mode if no arguments
    if not args.url and not args.search:
        print("🎬 YouTube Downloader - Interactive Mode")
        print("=" * 40)
        
        mode = input("\nChoose mode:\n1. Download video/playlist\n2. Search and download\n3. Get video info\nEnter choice (1-3): ")
        
        if mode == "1":
            args.url = input("Enter YouTube URL: ")
            args.playlist = input("Is this a playlist? (y/n): ").lower().startswith('y')
            
        elif mode == "2":
            args.search = input("Enter search query: ")
            args.max_videos = int(input("How many results to download (default 5): ") or 5)
            
        elif mode == "3":
            args.url = input("Enter YouTube URL: ")
            args.info = True
            
        else:
            print("❌ Invalid choice")
            return
        
        # Get additional options
        if not args.info:
            args.audio_only = input("Audio only? (y/n): ").lower().startswith('y')
            if not args.audio_only:
                quality_choice = input("Quality (1=best, 2=720p, 3=480p, 4=worst): ")
                quality_map = {'1': 'best', '2': '720p', '3': '480p', '4': 'worst'}
                args.quality = quality_map.get(quality_choice, 'best')
    
    # Initialize downloader
    downloader = YouTubeDownloader(
        output_dir=args.output,
        quality=args.quality,
        audio_only=args.audio_only
    )
    
    # Handle different modes
    if args.info and args.url:
        # Show video info
        info = downloader.get_video_info(args.url)
        if 'error' in info:
            print(f"❌ Error: {info['error']}")
        else:
            print(f"\n📺 Video Information:")
            print(f"Title: {info['title']}")
            print(f"Uploader: {info['uploader']}")
            print(f"Duration: {info['duration']} seconds")
            print(f"Views: {info['view_count']:,}")
            print(f"Upload Date: {info['upload_date']}")
            print(f"Description: {info['description']}")
            
    elif args.list_formats and args.url:
        # List available formats
        ydl_opts = {'listformats': True}
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.extract_info(args.url, download=False)
            
    elif args.search:
        # Search and download
        max_results = args.max_videos or 5
        downloader.search_and_download(args.search, max_results)
        
    elif args.url:
        # Download video or playlist
        if args.playlist:
            downloader.download_playlist(args.url, args.max_videos)
        else:
            downloader.download_video(args.url)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()