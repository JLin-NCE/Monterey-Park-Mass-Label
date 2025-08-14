"""
photo_polygon.py
----------------
Core spatial analysis pipeline: scans images, extracts GPS (via gps_extraction),
does spatial join with polygons, writes CSVs, and (optionally) organizes files.

# CHANGES FROM MONOLITH:
- Pulled out: process_single_image and categorize_photos_by_polygons
- Added explicit imports from gps_extraction and org_utils
- Minor safety/typing cleanups, identical behavior preserved
"""

import os
import warnings
from typing import Dict, Any, Optional, List

import pandas as pd
import geopandas as gpd
from shapely.geometry import Point
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm

from gps_extraction import get_gps_coordinates
from org_utils import copy_and_organize_images

warnings.filterwarnings('ignore')

IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.tiff', '.tif', '.bmp'}

def process_single_image(image_path: str, photos_directory: str) -> Dict[str, Any]:
    """Process a single image to extract GPS coordinates."""
    try:
        lat, lon, method_used = get_gps_coordinates(image_path)
        rel_dir = os.path.relpath(os.path.dirname(image_path), photos_directory)
        if rel_dir == '.':
            rel_dir = 'root'
        return {
            'filename': os.path.basename(image_path),
            'full_path': image_path,
            'subdirectory': rel_dir,
            'latitude': lat,
            'longitude': lon,
            'has_gps': lat is not None and lon is not None,
            'gps_method': method_used
        }
    except Exception:
        rel_dir = os.path.relpath(os.path.dirname(image_path), photos_directory)
        return {
            'filename': os.path.basename(image_path),
            'full_path': image_path,
            'subdirectory': rel_dir,
            'latitude': None,
            'longitude': None,
            'has_gps': False,
            'gps_method': 'error'
        }

def _scan_images(photos_directory: str) -> List[str]:
    """Scan a directory tree for image files."""
    image_files: List[str] = []
    for root, _, files in os.walk(photos_directory):
        for file in files:
            if any(file.lower().endswith(ext) for ext in IMAGE_EXTENSIONS):
                image_files.append(os.path.join(root, file))
    return image_files

def _add_polygon_labels(photos_in_polygons: gpd.GeoDataFrame, gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Attach human-readable polygon labels and attributes to joined photos."""
    if len(photos_in_polygons) == 0:
        return photos_in_polygons

    for idx, row in photos_in_polygons.iterrows():
        try:
            polygon_idx = int(row['index_right'])
            polygon_row = gdf.iloc[polygon_idx]

            # Street name
            street_name = None
            for name_col in ['STREET', 'Street', 'street_name', 'StreetName', 'NAME', 'name']:
                if name_col in polygon_row and pd.notna(polygon_row[name_col]):
                    street_name = str(polygon_row[name_col]).strip()
                    break

            # Street id
            street_id = None
            for id_col in ['STREETID', 'StreetID', 'ID', 'FID', 'OBJECTID', 'street_id']:
                if id_col in polygon_row and pd.notna(polygon_row[id_col]):
                    street_id = str(polygon_row[id_col]).strip()
                    break

            # Format: StreetName - StreetName - StreetID
            if street_name and street_id:
                polygon_label = f"{street_name} - {street_name} - {street_id}"
            elif street_name:
                polygon_label = f"{street_name} - {street_name} - "
            elif street_id:
                polygon_label = f" -  - {street_id}"
            else:
                polygon_label = f"Polygon_{polygon_idx} - Polygon_{polygon_idx} - {polygon_idx}"

            photos_in_polygons.at[idx, 'polygon_label'] = polygon_label

            # Add all polygon attributes
            for col in gdf.columns:
                if col != 'geometry':
                    photos_in_polygons.at[idx, f'polygon_{col}'] = polygon_row[col]

        except Exception as e:
            print(f"⚠️  Warning: Could not add polygon attributes for photo {row.get('filename','unknown')}: {e}")
            continue

    return photos_in_polygons

def categorize_photos_by_polygons(
    shapefile_path: str,
    photos_directory: str,
    output_csv_path: Optional[str] = None,
    copy_directory: Optional[str] = None,
    max_workers: int = 8
):
    """
    Main function to categorize photos by shapefile polygons.
    If copy_directory is provided, images will be copied and organized by polygon labels.
    """
    print("🗺️  Loading shapefile...")
    try:
        gdf = gpd.read_file(shapefile_path)
        print(f"✅ Loaded shapefile with {len(gdf)} polygons")
        print(f"📍 Shapefile CRS: {gdf.crs}")
        print(f"📋 Available attributes: {list(gdf.columns)}")

        gdf = gdf.reset_index(drop=True)
        print(f"🔧 Reset polygon indices to: {gdf.index.tolist()[:5]}..." if len(gdf) > 5 else f"🔧 Reset polygon indices to: {gdf.index.tolist()}")

        # Ensure WGS84 for point-in-polygon
        if str(gdf.crs) != 'EPSG:4326':
            print("🔄 Converting to WGS84 coordinate system...")
            gdf = gdf.to_crs('EPSG:4326')
    except Exception as e:
        print(f"❌ Error loading shapefile: {e}")
        return None

    print(f"\n📂 Scanning for images in: {photos_directory}")
    image_files = _scan_images(photos_directory)
    print(f"🖼️  Found {len(image_files)} image files")
    if len(image_files) == 0:
        print("❌ No image files found!")
        return None

    # TEST MODE: cap to first 1000
    if len(image_files) > 1000:
        print(f"🧪 TESTING MODE: Processing first 1000 images out of {len(image_files)} total")
        image_files = image_files[:1000]
    else:
        print(f"📝 Processing all {len(image_files)} images")

    print(f"\n🔍 Extracting GPS coordinates using {max_workers} threads...")
    photo_data = []
    from concurrent.futures import ThreadPoolExecutor, as_completed
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(process_single_image, path, photos_directory): path for path in image_files}
        with tqdm(total=len(image_files), desc="Processing images", unit="img") as pbar:
            for fut in as_completed(futures):
                try:
                    photo_data.append(fut.result())
                except Exception as e:
                    print(f"⚠️  Error processing image: {e}")
                pbar.update(1)

    photos_df = pd.DataFrame(photo_data)
    photos_with_gps = photos_df[photos_df['has_gps']].copy()

    print(f"\n📊 GPS Summary:")
    print(f"   • Total images: {len(photos_df)}")
    print(f"   • Images with GPS: {len(photos_with_gps)}")
    print(f"   • Images without GPS: {len(photos_df) - len(photos_with_gps)}")

    if len(photos_with_gps) > 0:
        print(f"\n🔧 GPS Extraction Method Success:")
        for method, count in photos_with_gps['gps_method'].value_counts().items():
            pct = (count / len(photos_with_gps)) * 100
            print(f"   • {method}: {count} photos ({pct:.1f}%)")

    if len(photos_with_gps) == 0:
        print("❌ No photos with GPS coordinates found!")
        return photos_df

    print(f"\n🎯 Performing spatial intersection analysis...")
    geometry = [Point(row['longitude'], row['latitude']) for _, row in photos_with_gps.iterrows()]
    photos_gdf = gpd.GeoDataFrame(photos_with_gps, geometry=geometry, crs='EPSG:4326')

    result = gpd.sjoin(photos_gdf, gdf, how='left', predicate='within')
    photos_in_polygons = result[result['index_right'].notna()].copy()
    photos_outside = result[result['index_right'].isna()].copy()

    photos_in_polygons = _add_polygon_labels(photos_in_polygons, gdf)

    print(f"\n🎯 Spatial Analysis Results:")
    print(f"   • Photos inside polygons: {len(photos_in_polygons)}")
    print(f"   • Photos outside polygons: {len(photos_outside)}")

    # Copy and organize images
    if copy_directory and len(photos_in_polygons) > 0:
        print(f"\n📁 Copying and organizing images to: {copy_directory}")
        copied = copy_and_organize_images(photos_in_polygons, copy_directory)
        print(f"✅ Successfully copied {copied} images")

    # Per-polygon summary (console)
    if len(photos_in_polygons) > 0:
        print(f"\n📋 Photos per polygon:")
        counts = photos_in_polygons['index_right'].value_counts().sort_index()
        for polygon_idx, count in counts.items():
            try:
                polygon_idx = int(polygon_idx)
                polygon_row = gdf.iloc[polygon_idx]

                street_name = None
                for name_col in ['STREET', 'Street', 'street_name', 'StreetName', 'NAME', 'name']:
                    if name_col in polygon_row and pd.notna(polygon_row[name_col]):
                        street_name = str(polygon_row[name_col]).strip()
                        break

                street_id = None
                for id_col in ['STREETID', 'StreetID', 'ID', 'FID', 'OBJECTID', 'street_id']:
                    if id_col in polygon_row and pd.notna(polygon_row[id_col]):
                        street_id = str(polygon_row[id_col]).strip()
                        break

                if street_name and street_id:
                    label = f"{street_name} - {street_name} - {street_id}"
                elif street_name:
                    label = f"{street_name} - {street_name} - "
                elif street_id:
                    label = f" -  - {street_id}"
                else:
                    label = f"Polygon_{polygon_idx} - Polygon_{polygon_idx} - {polygon_idx}"

                print(f"   • Polygon {polygon_idx} ({label}): {count} photos")
            except Exception as e:
                print(f"   • Polygon {polygon_idx} (Error reading details): {count} photos - {e}")

    # Save CSVs
    if output_csv_path:
        print(f"\n💾 Saving results to: {output_csv_path}")
        os.makedirs(os.path.dirname(output_csv_path) if os.path.dirname(output_csv_path) else '.', exist_ok=True)
        final_result = result.drop('geometry', axis=1) if 'geometry' in result.columns else result
        final_result.to_csv(output_csv_path, index=False)
        print("✅ Results saved!")

        base_path = os.path.splitext(output_csv_path)[0]

        # Polygon summary CSV
        if len(photos_in_polygons) > 0:
            polygon_summary = []
            for polygon_idx, count in photos_in_polygons['index_right'].value_counts().sort_index().items():
                try:
                    polygon_idx = int(polygon_idx)
                    polygon_row = gdf.iloc[polygon_idx]

                    street_name = None
                    for name_col in ['STREET', 'Street', 'street_name', 'StreetName', 'NAME', 'name']:
                        if name_col in polygon_row and pd.notna(polygon_row[name_col]):
                            street_name = str(polygon_row[name_col]).strip()
                            break

                    street_id = None
                    for id_col in ['STREETID', 'StreetID', 'ID', 'FID', 'OBJECTID', 'street_id']:
                        if id_col in polygon_row and pd.notna(polygon_row[id_col]):
                            street_id = str(polygon_row[id_col]).strip()
                            break

                    if street_name and street_id:
                        label = f"{street_name} - {street_name} - {street_id}"
                    elif street_name:
                        label = f"{street_name} - {street_name} - "
                    elif street_id:
                        label = f" -  - {street_id}"
                    else:
                        label = f"Polygon_{polygon_idx} - Polygon_{polygon_idx} - {polygon_idx}"

                    row = {'polygon_index': polygon_idx, 'photo_count': count, 'polygon_label': label}
                    for col in gdf.columns:
                        if col != 'geometry':
                            row[f'polygon_{col}'] = polygon_row[col]
                    polygon_summary.append(row)
                except Exception as e:
                    polygon_summary.append({
                        'polygon_index': polygon_idx,
                        'photo_count': count,
                        'polygon_label': f"Error_{polygon_idx}",
                        'error': str(e)
                    })
            pd.DataFrame(polygon_summary).to_csv(f"{base_path}_polygon_summary.csv", index=False)

        # Photos outside polygons CSV
        if len(photos_outside) > 0:
            outside_clean = photos_outside.drop('geometry', axis=1) if 'geometry' in photos_outside.columns else photos_outside
            outside_clean.to_csv(f"{base_path}_photos_outside_polygons.csv", index=False)

        # Optionally copy CSVs into organized folder
        if copy_directory:
            print(f"\n📋 Copying CSV results to organized directory...")
            try:
                import shutil
                shutil.copy2(output_csv_path, os.path.join(copy_directory, "analysis_results.csv"))
                if len(photos_in_polygons) > 0:
                    shutil.copy2(f"{base_path}_polygon_summary.csv", os.path.join(copy_directory, "polygon_summary.csv"))
                if len(photos_outside) > 0:
                    shutil.copy2(f"{base_path}_photos_outside_polygons.csv", os.path.join(copy_directory, "photos_outside_polygons.csv"))
                print("✅ CSV results copied.")
            except Exception as e:
                print(f"⚠️  Warning: Could not copy CSV results: {e}")

    return {
        'all_photos': photos_df,
        'photos_with_gps': photos_with_gps,
        'photos_in_polygons': photos_in_polygons,
        'photos_outside_polygons': photos_outside,
        'spatial_result': result,
        'shapefile': gdf
    }
