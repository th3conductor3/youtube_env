#!/usr/bin/env python3
"""
Test script for the isolated YouTube download functions
"""

import sys
from pathlib import Path

# Add the current directory to Python path so we can import our modules
sys.path.append(str(Path(__file__).parent))

from youtube_download_functions import (
    download_single_video,
    get_playlist_info,
    download_playlist_videos,
    download_and_stitch_playlist,
    stitch_videos_with_ffmpeg
)


def test_video_info():
    """Test getting video info without downloading"""
    print("🧪 Testing video info extraction...")
    
    # Test with a popular video (you can change this)
    test_video = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"  # Rick Roll for testing
    
    print(f"Getting info for: {test_video}")
    
    # We'll simulate this by using the playlist function with a single video
    # In a real scenario, you'd extract info directly
    print("Note: For single video info, you'd typically extract metadata first")


def test_playlist_info():
    """Test getting playlist info without downloading"""
    print("🧪 Testing playlist info extraction...")
    
    # Example playlist URL (you can change this)
    test_playlist = "https://www.youtube.com/playlist?list=PLZHQObOWTQDPD3MizzM2xVFitgF8hE_ab"
    
    info = get_playlist_info(test_playlist)
    
    if info:
        print(f"✅ Playlist Info Retrieved:")
        print(f"   Title: {info['title']}")
        print(f"   Videos: {info['video_count']}")
        print(f"   Uploader: {info['uploader']}")
        print(f"   First 3 videos:")
        for i, entry in enumerate(info['entries'][:3]):
            print(f"     {i+1}. {entry.get('title', 'Unknown')}")
    else:
        print("❌ Failed to get playlist info")


def test_single_video_download():
    """Test downloading a single video"""
    print("🧪 Testing single video download...")
    
    video_url = input("Enter a YouTube video URL to test (or press Enter to skip): ").strip()
    
    if not video_url:
        print("⏭️  Skipping single video test")
        return
    
    result = download_single_video(
        video_url,
        output_folder="test_downloads/single",
        quality="480p"  # Lower quality for faster testing
    )
    
    if result['success']:
        print(f"✅ Successfully downloaded: {result['title']}")
        print(f"   Duration: {result['duration']} seconds")
        print(f"   Output: {result['output_folder']}")
    else:
        print(f"❌ Download failed: {result['error']}")


def test_playlist_download():
    """Test downloading a few videos from a playlist"""
    print("🧪 Testing playlist download (limited to 2 videos)...")
    
    playlist_url = input("Enter a YouTube playlist URL to test (or press Enter to skip): ").strip()
    
    if not playlist_url:
        print("⏭️  Skipping playlist test")
        return
    
    # First show info
    info = get_playlist_info(playlist_url)
    if info:
        print(f"📋 Playlist: {info['title']} ({info['video_count']} videos)")
        
        if input("Proceed with download test? (y/n): ").lower().startswith('y'):
            result = download_playlist_videos(
                playlist_url,
                output_folder="test_downloads/playlist",
                quality="480p",
                max_videos=2  # Limit for testing
            )
            
            if result['success']:
                print(f"✅ Downloaded {result['downloaded']}/{result['total_videos']} videos")
                print(f"   Output: {result['output_folder']}")
                
                # Test stitching if we got videos
                if result['downloaded'] > 1:
                    if input("Test video stitching? (y/n): ").lower().startswith('y'):
                        stitch_success = stitch_videos_with_ffmpeg(
                            result['output_folder'],
                            "test_downloads/stitched_test.mp4"
                        )
                        if stitch_success:
                            print("✅ Stitching test successful!")
            else:
                print(f"❌ Playlist download failed: {result.get('error', 'Unknown error')}")


def test_download_and_stitch():
    """Test the complete download and stitch workflow"""
    print("🧪 Testing complete download and stitch workflow...")
    
    playlist_url = input("Enter a YouTube playlist URL for stitch test (or press Enter to skip): ").strip()
    
    if not playlist_url:
        print("⏭️  Skipping download and stitch test")
        return
    
    result = download_and_stitch_playlist(
        playlist_url,
        output_folder="test_downloads/stitch_temp",
        episodes_folder="test_downloads/episodes",
        quality="480p",
        max_videos=3,  # Limit for testing
        keep_individual_files=False
    )
    
    if result['success']:
        print(f"✅ Complete workflow successful!")
        print(f"   Downloaded: {result['downloaded']} videos")
        if result.get('stitch_success'):
            print(f"   Stitched file: {result['stitched_file']}")
        else:
            print("   ⚠️  Stitching failed or skipped")
    else:
        print(f"❌ Workflow failed: {result.get('error', 'Unknown error')}")


def main():
    """Main test runner"""
    print("🎬 YouTube Download Functions Test Suite")
    print("=" * 50)
    
    print("\nThis test suite will help you verify the extracted functionality.")
    print("You can test with real URLs or skip tests you don't want to run.")
    print("\nAvailable tests:")
    print("1. 📊 Playlist info extraction (no download)")
    print("2. 📹 Single video download")
    print("3. 📋 Playlist download (limited)")
    print("4. 🧩 Complete download and stitch workflow")
    print("5. 🚀 Run all tests")
    
    choice = input("\nChoose test (1-5): ").strip()
    
    if choice == "1":
        test_playlist_info()
    elif choice == "2":
        test_single_video_download()
    elif choice == "3":
        test_playlist_download()
    elif choice == "4":
        test_download_and_stitch()
    elif choice == "5":
        print("🚀 Running all tests...")
        test_playlist_info()
        print("\n" + "="*30 + "\n")
        test_single_video_download()
        print("\n" + "="*30 + "\n")
        test_playlist_download()
        print("\n" + "="*30 + "\n")
        test_download_and_stitch()
    else:
        print("❌ Invalid choice")
        return
    
    print("\n🎉 Test completed!")
    print("\nFiles structure created:")
    test_dir = Path("test_downloads")
    if test_dir.exists():
        for item in test_dir.rglob("*"):
            if item.is_file():
                size = item.stat().st_size
                size_mb = size / (1024*1024)
                print(f"   📄 {item.relative_to(test_dir)} ({size_mb:.1f} MB)")


if __name__ == "__main__":
    main()