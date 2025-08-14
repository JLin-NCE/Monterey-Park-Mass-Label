"""
gps_extraction.py
-----------------
Extract GPS coordinates from images using multiple fallback methods.

# CHANGES FROM MONOLITH:
- Pulled out: get_gps_coordinates and all method-specific helpers
  (exiftool, exifread, piexif, PIL) for reuse and testing in isolation.
"""

import json
import subprocess
from typing import Optional, Tuple

def get_gps_coordinates(image_path: str) -> Tuple[Optional[float], Optional[float], str]:
    """
    Extract GPS coordinates using multiple methods for better reliability.
    Returns (lat, lon, method_used).
    """
    # Method 1: Try exiftool (most reliable if available)
    lat, lon = get_gps_exiftool(image_path)
    if lat is not None and lon is not None:
        return lat, lon, "exiftool"
    
    # Method 2: Try exifread library
    lat, lon = get_gps_exifread(image_path)
    if lat is not None and lon is not None:
        return lat, lon, "exifread"
    
    # Method 3: Try piexif library
    lat, lon = get_gps_piexif(image_path)
    if lat is not None and lon is not None:
        return lat, lon, "piexif"
    
    # Method 4: Try PIL as fallback
    lat, lon = get_gps_pil_fallback(image_path)
    if lat is not None and lon is not None:
        return lat, lon, "PIL"
    
    return None, None, "none"

def get_gps_exiftool(image_path: str):
    """Method 1: Use exiftool command line (most reliable)."""
    try:
        result = subprocess.run(
            ['exiftool', '-GPSLatitude', '-GPSLongitude', '-GPSLatitudeRef', '-GPSLongitudeRef', '-j', '-n', image_path],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0 and result.stdout.strip():
            data = json.loads(result.stdout)[0]
            lat = data.get('GPSLatitude')
            lon = data.get('GPSLongitude')
            if lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180:
                return lat, lon
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError, FileNotFoundError, json.JSONDecodeError):
        pass
    return None, None

def get_gps_exifread(image_path: str):
    """Method 2: Use exifread library."""
    try:
        import exifread
        with open(image_path, 'rb') as f:
            tags = exifread.process_file(f, details=False)

        lat_ref = tags.get('GPS GPSLatitudeRef')
        lat = tags.get('GPS GPSLatitude')
        lon_ref = tags.get('GPS GPSLongitudeRef')
        lon = tags.get('GPS GPSLongitude')
        if not all([lat_ref, lat, lon_ref, lon]):
            return None, None

        def convert_to_degrees(value):
            if hasattr(value, 'values') and len(value.values) == 3:
                try:
                    degrees = float(value.values[0].num) / float(value.values[0].den)
                    minutes = float(value.values[1].num) / float(value.values[1].den)
                    seconds = float(value.values[2].num) / float(value.values[2].den)
                    return degrees + (minutes / 60.0) + (seconds / 3600.0)
                except (ZeroDivisionError, AttributeError):
                    return None
            return None

        lat_deg = convert_to_degrees(lat)
        lon_deg = convert_to_degrees(lon)
        if lat_deg is None or lon_deg is None:
            return None, None

        if str(lat_ref) == 'S':
            lat_deg = -lat_deg
        if str(lon_ref) == 'W':
            lon_deg = -lon_deg

        if -90 <= lat_deg <= 90 and -180 <= lon_deg <= 180:
            return lat_deg, lon_deg
    except Exception:
        pass
    return None, None

def get_gps_piexif(image_path: str):
    """Method 3: Use piexif library."""
    try:
        import piexif
        exif_data = piexif.load(image_path)
        gps_ifd = exif_data.get('GPS', {})
        if not gps_ifd:
            return None, None

        def convert_to_degrees(coord_tuple):
            if len(coord_tuple) == 3:
                degrees = coord_tuple[0][0] / coord_tuple[0][1]
                minutes = coord_tuple[1][0] / coord_tuple[1][1]
                seconds = coord_tuple[2][0] / coord_tuple[2][1]
                return degrees + (minutes / 60.0) + (seconds / 3600.0)
            return None

        lat_data = gps_ifd.get(piexif.GPSIFD.GPSLatitude)
        lat_ref = gps_ifd.get(piexif.GPSIFD.GPSLatitudeRef, b'N').decode('ascii')
        lon_data = gps_ifd.get(piexif.GPSIFD.GPSLongitude)
        lon_ref = gps_ifd.get(piexif.GPSIFD.GPSLongitudeRef, b'E').decode('ascii')
        if not all([lat_data, lon_data]):
            return None, None

        lat = convert_to_degrees(lat_data)
        lon = convert_to_degrees(lon_data)
        if lat is None or lon is None:
            return None, None

        if lat_ref == 'S':
            lat = -lat
        if lon_ref == 'W':
            lon = -lon

        if -90 <= lat <= 90 and -180 <= lon <= 180:
            return lat, lon
    except Exception:
        pass
    return None, None

def get_gps_pil_fallback(image_path: str):
    """Method 4: PIL fallback (original method)."""
    try:
        from PIL import Image
        from PIL.ExifTags import TAGS, GPSTAGS
        with Image.open(image_path) as image:
            exifdata = image.getexif()
            gps_info = {}

            if 'GPSInfo' in exifdata:
                gps_info = exifdata['GPSInfo']
            else:
                for tag, value in exifdata.items():
                    if TAGS.get(tag) == 'GPSInfo':
                        gps_info = value
                        break

            if not gps_info or not isinstance(gps_info, dict):
                return None, None

            def convert_to_degrees(value):
                if isinstance(value, (list, tuple)) and len(value) == 3:
                    degrees = float(value[0])
                    minutes = float(value[1])
                    seconds = float(value[2])
                    return degrees + (minutes / 60.0) + (seconds / 3600.0)
                return float(value)

            lat, lon, lat_ref, lon_ref = None, None, None, None
            for key, value in gps_info.items():
                gps_tag = GPSTAGS.get(key, str(key)) if isinstance(key, int) else key
                if key == 1 or gps_tag == 'GPSLatitudeRef':
                    lat_ref = value
                elif key == 2 or gps_tag == 'GPSLatitude':
                    lat = convert_to_degrees(value)
                elif key == 3 or gps_tag == 'GPSLongitudeRef':
                    lon_ref = value
                elif key == 4 or gps_tag == 'GPSLongitude':
                    lon = convert_to_degrees(value)

            if lat is not None and lat_ref == 'S':
                lat = -lat
            if lon is not None and lon_ref == 'W':
                lon = -lon

            if lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180:
                return lat, lon
    except Exception:
        pass
    return None, None
