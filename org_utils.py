"""
org_utils.py
------------
Utility helpers for categorizing and copying images into an organized
folder structure by polygon and viewpoint.

# CHANGES FROM MONOLITH:
- Pulled out: determine_photo_category and copy_and_organize_images
  so file I/O and organization logic is isolated from analysis.
"""

import os
import shutil
import pandas as pd  # only used for typing clarity in docstrings (optional)

def determine_photo_category(subdirectory: str) -> str:
    """
    Determine photo category based on subdirectory name.
    """
    subdir_lower = (subdirectory or "").lower()
    if 'front center' in subdir_lower or 'front_center' in subdir_lower or 'frontcenter' in subdir_lower:
        return 'Front Center'
    elif 'front left' in subdir_lower or 'front_left' in subdir_lower or 'frontleft' in subdir_lower:
        return 'Front Left'
    elif 'front right' in subdir_lower or 'front_right' in subdir_lower or 'frontright' in subdir_lower:
        return 'Front Right'
    else:
        if 'center' in subdir_lower or 'centre' in subdir_lower:
            return 'Front Center'
        elif 'left' in subdir_lower:
            return 'Front Left'
        elif 'right' in subdir_lower:
            return 'Front Right'
        else:
            return 'Uncategorized'

def copy_and_organize_images(photos_in_polygons, copy_directory: str) -> int:
    """
    Copy and organize images by polygon labels and categories.

    Parameters
    ----------
    photos_in_polygons : pd.DataFrame/GeoDataFrame
        Must include columns: ['polygon_label', 'subdirectory', 'full_path', 'filename'].
    copy_directory : str
        Destination base directory.

    Returns
    -------
    int : number of files successfully copied.
    """
    copied_count = 0
    os.makedirs(copy_directory, exist_ok=True)
    print(f"📂 Organizing {len(photos_in_polygons)} photos...")

    # Group photos by polygon label for better organization
    polygon_groups = photos_in_polygons.groupby('polygon_label')
    for polygon_label, group in polygon_groups:
        print(f"\n📁 Processing polygon: {polygon_label}")
        print(f"   📸 {len(group)} photos to copy")

        # Group by category within each polygon
        category_groups = group.groupby('subdirectory')
        for subdirectory, category_group in category_groups:
            category = determine_photo_category(subdirectory)
            dest_dir = os.path.join(copy_directory, polygon_label, category)
            os.makedirs(dest_dir, exist_ok=True)
            print(f"   📂 Category: {category} ({len(category_group)} photos)")

            for _, photo_row in category_group.iterrows():
                try:
                    source_path = photo_row['full_path']
                    filename = photo_row['filename']
                    dest_path = os.path.join(dest_dir, filename)

                    shutil.copy2(source_path, dest_path)
                    copied_count += 1
                    if copied_count % 50 == 0:
                        print(f"      ⏳ Copied {copied_count} files so far...")
                except Exception as e:
                    print(f"      ❌ Error copying {photo_row.get('filename','<unknown>')}: {e}")
                    continue

    return copied_count
