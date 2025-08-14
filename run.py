"""
run.py
------
Entry point with configuration and environment checks.

# CHANGES FROM MONOLITH:
- Keeps your original config block and method-availability checks.
- Calls into photo_polygon.categorize_photos_by_polygons.
"""

import os
import subprocess

from photo_polygon import categorize_photos_by_polygons

# Handle missing image_labeling module gracefully
try:
    from image_labeling import add_labels_to_image
    IMAGE_LABELING_AVAILABLE = True
    print("✅ Image labeling module loaded successfully.")
except ImportError:
    IMAGE_LABELING_AVAILABLE = False
    print("⚠️  Note: image_labeling module not found. Image labeling will be skipped.")

def _check_gps_methods():
    print("🔍 Checking available GPS extraction methods:")
    methods_available = []

    # exiftool
    try:
        subprocess.run(['exiftool', '-ver'], capture_output=True, timeout=5)
        methods_available.append("✅ exiftool (command line)")
        print("   ✅ exiftool (command line) - BEST METHOD")
    except Exception:
        print("   ❌ exiftool (command line) - Install from: https://exiftool.org/")

    # exifread
    try:
        import exifread  # noqa: F401
        methods_available.append("✅ exifread library")
        print("   ✅ exifread library")
    except ImportError:
        print("   ❌ exifread library - Install with: pip install ExifRead")

    # piexif
    try:
        import piexif  # noqa: F401
        methods_available.append("✅ piexif library")
        print("   ✅ piexif library")
    except ImportError:
        print("   ❌ piexif library - Install with: pip install piexif")

    # PIL
    try:
        from PIL import Image  # noqa: F401
        methods_available.append("✅ PIL (fallback)")
        print("   ✅ PIL (fallback method)")
    except ImportError:
        print("   ❌ PIL library - Install with: pip install Pillow")

    if not methods_available:
        print("\n❌ No GPS extraction methods available! Please install at least one:")
        print("   • pip install ExifRead")
        print("   • pip install piexif")
        print("   • pip install Pillow")
        print("   • Install exiftool from: https://exiftool.org/")
    else:
        print(f"\n📋 Will use {len(methods_available)} available methods in order of reliability")

def main():
    # ======== CONFIG (edit paths as needed) ========
    shapefile_path = r"C:\Users\JLin\Downloads\Mass Label Monterey Park Imagery\Monterey Park Shapefile\Monterey_Park_Shapefile.shp"
    photos_directory = r"\\169.254.6.205\Region 30\Monterey Park\2025\2025MPCAPRO"
    output_csv = r"C:\Users\JLin\Downloads\Mass Label Monterey Park Imagery\photo_polygon_analysis.csv"
    copy_directory = r"\\169.254.6.205\Region 30\Monterey Park\2025\Monterey Park Labeled Images"
    # ==============================================

    print("🚀 Starting Photo-Polygon Categorization & Organization")
    print("📂 Polygon Label Format: StreetName - StreetName - StreetID")
    print("📍 Images will be copied and organized by polygon labels")
    print("=" * 50)

    _check_gps_methods()

    results = categorize_photos_by_polygons(
        shapefile_path=shapefile_path,
        photos_directory=photos_directory,
        output_csv_path=output_csv,
        copy_directory=copy_directory,
        max_workers=8
    )

    if results:
        print("\n🎉 Analysis complete!")
        print(f"📊 Check your results in: {os.path.dirname(output_csv)}")
        
        if copy_directory and IMAGE_LABELING_AVAILABLE:
            print(f"\n🖼️ Creating labeled images and organizing in: {copy_directory}")
            
            # Create a lookup dictionary for GPS coordinates
            coord_lookup = {}
            if 'photos_in_polygons' in results:
                for _, row in results['photos_in_polygons'].iterrows():
                    filename = row['filename']
                    if row['has_gps'] and row['latitude'] is not None:
                        coord_lookup[filename] = (row['latitude'], row['longitude'])
            
            # Process and organize images directly as labeled versions
            labeled_count = 0
            photos_in_polygons = results.get('photos_in_polygons', [])
            
            if len(photos_in_polygons) > 0:
                print(f"📸 Processing {len(photos_in_polygons)} photos with GPS coordinates...")
                
                # Group photos by polygon label for organization
                polygon_groups = photos_in_polygons.groupby('polygon_label')
                
                for polygon_label, group in polygon_groups:
                    print(f"\n📂 Processing polygon: {polygon_label}")
                    print(f"   📸 {len(group)} photos to process")
                    
                    # Group by category within each polygon
                    for _, photo_row in group.iterrows():
                        try:
                            # Determine photo category from subdirectory
                            from org_utils import determine_photo_category
                            category = determine_photo_category(photo_row['subdirectory'])
                            
                            # Create destination directory
                            dest_dir = os.path.join(copy_directory, polygon_label, category)
                            os.makedirs(dest_dir, exist_ok=True)
                            
                            # Get source and destination paths
                            source_path = photo_row['full_path']
                            filename = photo_row['filename']
                            # Output ONLY labeled version (no "labeled_" prefix needed since it's the only version)
                            dest_path = os.path.join(dest_dir, filename)
                            
                            # Get coordinates for this file
                            coordinates = coord_lookup.get(filename)
                            
                            # Use the polygon label as the title
                            title = polygon_label
                            
                            # Create labeled image directly in final location
                            add_labels_to_image(
                                image_path=source_path,
                                output_path=dest_path,
                                folder_name=title,
                                nce_logo_path=r"C:\Users\JLin\Downloads\Mass Label Monterey Park Imagery\NCE_Logo_With_White_Background.jpg",
                                city_logo_path=r"C:\Users\JLin\Downloads\Mass Label Monterey Park Imagery\Monterey Park City Logo.png",
                                coordinates=coordinates
                            )
                            
                            labeled_count += 1
                            if labeled_count % 25 == 0:
                                print(f"   ✅ Processed {labeled_count} images...")
                                
                        except Exception as e:
                            print(f"   ❌ Error processing {photo_row.get('filename','<unknown>')}: {e}")
                            continue
                
                print(f"\n🎉 Complete! Created {labeled_count} labeled images organized by polygon and category.")
                print(f"📂 All images are in: {copy_directory}")
                print("ℹ️  Only labeled versions saved - originals preserved in source location.")
            
        elif copy_directory and not IMAGE_LABELING_AVAILABLE:
            print(f"\n📂 Copying and organizing images to: {copy_directory}")
            copied = copy_and_organize_images(photos_in_polygons, copy_directory)
            print(f"✅ Successfully copied {copied} images")
            print("⚠️  Note: Images are unlabeled (image_labeling module not available)")
            
        elif not copy_directory:
            print("\n📊 Analysis complete - no copy directory specified, so no images were organized.")
    else:
        print("\n❌ Analysis failed!")

if __name__ == "__main__":
    main()