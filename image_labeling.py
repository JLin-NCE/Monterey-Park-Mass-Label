"""
image_labeling.py
-----------------
Add professional labels, logos, and metadata to images.
"""

import os
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont
from typing import Optional

def add_labels_to_image(
    image_path: str,
    output_path: str,
    folder_name: str,
    nce_logo_path: str,
    city_logo_path: str,
    coordinates: Optional[tuple] = None,
    title_override: Optional[str] = None
):
    """
    Add professional labels and logos to an image while preserving all metadata.
    
    Layout:
    - Top Left: GPS Coordinates
    - Top Center: Title (folder name or override)
    - Top Right: Date and Time (DD/MM/YYYY HH:MM)
    - Bottom Left: Monterey Park Logo
    - Bottom Right: NCE Logo (NO BACKGROUND)
    """
    try:
        # Open the main image and preserve ALL metadata
        with Image.open(image_path) as img:
            # Preserve original metadata
            original_exif = img.info.get('exif')
            original_info = img.info.copy()
            
            # Convert to RGB if necessary (but preserve original mode info)
            if img.mode != 'RGB':
                img = img.convert('RGB')
            
            # Create a copy to work with
            labeled_img = img.copy()
            draw = ImageDraw.Draw(labeled_img)
            
            # Image dimensions
            img_width, img_height = labeled_img.size
            
            # Load fonts (try multiple options for better compatibility)
            title_font = load_font(size=int(img_height * 0.04))  # ~4% of image height
            text_font = load_font(size=int(img_height * 0.025))   # ~2.5% of image height
            
            # Colors
            white = (255, 255, 255)
            black = (0, 0, 0)
            shadow_color = (0, 0, 0, 128)  # Semi-transparent black
            
            # Smaller margin - push elements closer to corners
            margin = int(img_width * 0.01)  # Reduced from 2% to 1% of image width
            
            # === TOP LEFT: GPS Coordinates ===
            if coordinates:
                lat, lon = coordinates
                coord_text = f"GPS: {lat:.6f}, {lon:.6f}"
            else:
                coord_text = "GPS: Not Available"
            
            draw_text_with_shadow(draw, (margin, margin), coord_text, text_font, white, black)
            
            # === TOP CENTER: Title ===
            title = title_override or folder_name or "Labeled Images"
            title_bbox = draw.textbbox((0, 0), title, font=title_font)
            title_width = title_bbox[2] - title_bbox[0]
            title_x = (img_width - title_width) // 2
            
            draw_text_with_shadow(draw, (title_x, margin), title, title_font, white, black)
            
            # === TOP RIGHT: Date and Time ===
            # Try to get date/time from image EXIF, otherwise use current date/time
            try:
                from PIL.ExifTags import TAGS
                exif = img.getexif()
                date_taken = None
                for tag_id, value in exif.items():
                    tag = TAGS.get(tag_id, tag_id)
                    if tag == "DateTime":
                        # Format: 'YYYY:MM:DD HH:MM:SS'
                        date_taken = datetime.strptime(value, '%Y:%m:%d %H:%M:%S')
                        break
                
                if date_taken:
                    date_text = date_taken.strftime("%d/%m/%Y %I:%M %p")
                else:
                    date_text = datetime.now().strftime("%d/%m/%Y %I:%M %p")
            except:
                date_text = datetime.now().strftime("%d/%m/%Y %I:%M %p")
            
            date_bbox = draw.textbbox((0, 0), date_text, font=text_font)
            date_width = date_bbox[2] - date_bbox[0]
            date_x = img_width - date_width - margin
            
            draw_text_with_shadow(draw, (date_x, margin), date_text, text_font, white, black)
            
            # === BOTTOM LEFT: Monterey Park Logo ===
            if os.path.exists(city_logo_path):
                try:
                    logo_size = int(img_height * 0.15)  # 15% of image height
                    city_logo = resize_logo(city_logo_path, logo_size)
                    logo_y = img_height - city_logo.height - margin
                    labeled_img.paste(city_logo, (margin, logo_y), city_logo if city_logo.mode == 'RGBA' else None)
                except Exception as e:
                    print(f"Warning: Could not add city logo: {e}")
            
            # === BOTTOM RIGHT: NCE Logo (NO BACKGROUND) ===
            if os.path.exists(nce_logo_path):
                try:
                    # Just the logo, no background
                    logo_size = int(img_height * 0.15)  # 15% of image height
                    nce_logo = resize_logo(nce_logo_path, logo_size)
                    
                    # Position bottom-right with margin
                    final_x = img_width - nce_logo.width - margin
                    final_y = img_height - nce_logo.height - margin
                    
                    # Paste the logo directly (with transparency if available)
                    labeled_img.paste(nce_logo, (final_x, final_y), nce_logo if nce_logo.mode == 'RGBA' else None)

                except Exception as e:
                    print(f"Warning: Could not add NCE logo: {e}")
            
            # Save the labeled image with ALL original metadata preserved
            save_kwargs = {
                'quality': 95,
                'optimize': True,
            }
            
            # Preserve EXIF data
            if original_exif:
                save_kwargs['exif'] = original_exif
            
            # Preserve other metadata (ICC profile, etc.)
            for key, value in original_info.items():
                if key not in ['exif']:  # Don't duplicate exif
                    save_kwargs[key] = value
            
            labeled_img.save(output_path, **save_kwargs)
            
    except Exception as e:
        print(f"Error processing {image_path}: {e}")

def load_font(size: int):
    """Load the best available font for the given size."""
    font_options = [
        # Modern, professional fonts
        "arial.ttf", "Arial.ttf",
        "calibri.ttf", "Calibri.ttf",
        "segoeui.ttf", "SegoeUI.ttf",
        "helvetica.ttf", "Helvetica.ttf",
        # Fallback options
        "DejaVuSans.ttf",
        "LiberationSans-Regular.ttf",
    ]
    
    # Try system font paths
    font_paths = [
        "/System/Library/Fonts/",  # macOS
        "C:/Windows/Fonts/",       # Windows
        "/usr/share/fonts/truetype/dejavu/",  # Linux
        "/usr/share/fonts/TTF/",   # Linux
    ]
    
    # Try to load fonts
    for font_name in font_options:
        try:
            # Try loading directly (if in working directory)
            return ImageFont.truetype(font_name, size)
        except:
            # Try system font paths
            for path in font_paths:
                try:
                    full_path = os.path.join(path, font_name)
                    if os.path.exists(full_path):
                        return ImageFont.truetype(full_path, size)
                except:
                    continue
    
    # Fallback to default font
    try:
        return ImageFont.load_default()
    except:
        return None

def draw_text_with_shadow(draw, position, text, font, text_color, shadow_color, shadow_offset=2):
    """Draw text with a shadow for better readability."""
    x, y = position
    
    # Draw shadow
    draw.text((x + shadow_offset, y + shadow_offset), text, font=font, fill=shadow_color)
    # Draw main text
    draw.text((x, y), text, font=font, fill=text_color)

def resize_logo(logo_path: str, target_size: int):
    """Resize logo while maintaining aspect ratio."""
    with Image.open(logo_path) as logo:
        # Convert to RGBA to handle transparency
        if logo.mode != 'RGBA':
            logo = logo.convert('RGBA')
        
        # Calculate new size maintaining aspect ratio
        width, height = logo.size
        if width > height:
            new_width = target_size
            new_height = int((height * target_size) / width)
        else:
            new_height = target_size
            new_width = int((width * target_size) / height)
        
        return logo.resize((new_width, new_height), Image.Resampling.LANCZOS)

def batch_label_images(
    input_directory: str,
    output_directory: str,
    nce_logo_path: str,
    city_logo_path: str,
    folder_name: str = None
):
    """
    Batch process all images in a directory.
    """
    os.makedirs(output_directory, exist_ok=True)
    
    image_extensions = {'.jpg', '.jpeg', '.png', '.tiff', '.tif', '.bmp'}
    processed_count = 0
    
    for root, _, files in os.walk(input_directory):
        for file in files:
            if any(file.lower().endswith(ext) for ext in image_extensions):
                input_path = os.path.join(root, file)
                
                # Maintain directory structure in output
                rel_path = os.path.relpath(root, input_directory)
                if rel_path == '.':
                    output_dir = output_directory
                else:
                    output_dir = os.path.join(output_directory, rel_path)
                os.makedirs(output_dir, exist_ok=True)
                
                output_path = os.path.join(output_dir, f"labeled_{file}")
                
                # Use folder name as title if not provided
                current_folder = folder_name or os.path.basename(root) or "Labeled Images"
                
                add_labels_to_image(
                    image_path=input_path,
                    output_path=output_path,
                    folder_name=current_folder,
                    nce_logo_path=nce_logo_path,
                    city_logo_path=city_logo_path
                )
                
                processed_count += 1
                if processed_count % 10 == 0:
                    print(f"Processed {processed_count} images...")
    
    print(f"✅ Batch processing complete! Processed {processed_count} images.")