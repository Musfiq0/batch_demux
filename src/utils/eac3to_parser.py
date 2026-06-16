import re
from typing import List, Dict, Any


def parse_eac3to_output(text: str) -> Dict[str, Any]:
    """Parse eac3to output to extract files and tracks.

    This parser handles multiple eac3to output formats:
    1. Initial playlist listing: "1) 00612.mpls, ..."
    2. Individual playlist analysis: "1: Chapters, ..." (numbered tracks)
    3. m2ts file analysis: "1) Video: ..." 

    Returns: {"files": [ {"path": str, "tracks": [ {type, codec, language}, ... ] }, ... ] }
    """
    files = []
    lines = text.splitlines()
    current = None

    # file lines may present as:
    # 1) 00001.m2ts (BDMV/STREAMS/00001.m2ts)
    # or for playlists:
    # 1) 00001.mpls, 1:34:48
    #    [3+4+5+6].m2ts
    file_re = re.compile(r"^\s*\d+\)\s+(.+?\.(m2ts|mpls))(?:\s+\((.+?\.m2ts)\))?(?:,.*)?$", re.IGNORECASE)
    # track lines may be like "1) Video: ..." or lines starting with "- ..."
    track_re = re.compile(r"^\s*\d+\)\s*(Video|Audio|Subtitle|Chapters?):?\s*(.*)", re.IGNORECASE)
    # numbered track lines for individual playlist analysis: "1: Chapters, ..." or "2: h264/AVC, ..."
    numbered_track_re = re.compile(r"^\s*\d+:\s*(.*)", re.IGNORECASE)

    i = 0
    while i < len(lines):
        ln_raw = lines[i]
        ln = ln_raw.rstrip('\n')
        m = file_re.match(ln)
        if m:
            raw_path = m.group(1).strip()
            # if the header refers to a .mpls, the actual m2ts may be on the next line
            path = raw_path
            if raw_path.lower().endswith('.mpls'):
                # look ahead for a line that contains ".m2ts"
                j = i + 1
                while j < len(lines) and lines[j].strip() == '':
                    j += 1
                if j < len(lines) and '.m2ts' in lines[j].lower():
                    m2 = re.search(r"([\[\]\w\+\-]+\.m2ts)", lines[j], re.IGNORECASE)
                    if m2:
                        path = m2.group(1).strip()
            current = {"path": path, "tracks": []}
            files.append(current)
            i += 1
            continue

        # try standard labeled track lines
        m2 = track_re.match(ln)
        if m2 and current is not None:
            ttype = m2.group(1)
            rest = m2.group(2).strip()
            codec = None
            lang = None
            channels = None
            bitrate = None
            sample_rate = None
            
            parts = [p.strip() for p in rest.split(',') if p.strip()]
            if parts:
                codec = parts[0]
            
            # Extract audio details
            if ttype.lower() == 'audio':
                channel_match = re.search(r'(\d+\.\d+)\s+channels?', rest, re.IGNORECASE)
                if channel_match:
                    channels = channel_match.group(1)
                elif re.search(r'\bstereo\b', rest, re.IGNORECASE):
                    channels = "2.0"
                elif re.search(r'\bmono\b', rest, re.IGNORECASE):
                    channels = "1.0"
                elif re.search(r'\bmulti[-\s]?channel\b', rest, re.IGNORECASE):
                    channels = "multichannel"
                
                bitrate_match = re.search(r'(\d+)\s*kbps', rest, re.IGNORECASE)
                if bitrate_match:
                    bitrate = f"{bitrate_match.group(1)}kbps"
                
                sample_rate_match = re.search(r'(\d+)\s*kHz', rest, re.IGNORECASE)
                if sample_rate_match:
                    sample_rate = f"{sample_rate_match.group(1)}kHz"
            
            paren = re.search(r"\(([^)]+)\)", rest)
            if paren:
                lang = paren.group(1).split()[0]
            else:
                for p in reversed(parts[1:]):
                    if re.search(r"[A-Za-z]{2,}", p):
                        lang = p.split()[0]
                        break
            current["tracks"].append({
                "type": ttype, 
                "codec": codec, 
                "language": lang,
                "channels": channels,
                "bitrate": bitrate,
                "sample_rate": sample_rate
            })
            i += 1
            continue

        # handle numbered track lines from individual playlist analysis: "1: Chapters, ..." 
        m3 = numbered_track_re.match(ln)
        if m3:
            # If no current file context, create one (for individual playlist analysis)
            if current is None:
                current = {"path": "playlist_analysis", "tracks": []}
                files.append(current)
            
            txt = m3.group(1).strip()
            ttype = None
            codec = None
            lang = None
            channels = None
            bitrate = None
            sample_rate = None
            
            # classify track type based on content
            if txt.lower().startswith('chapters'):
                ttype = 'Chapters'
                codec = txt
            elif txt.lower().startswith('subtitle'):
                ttype = 'Subtitle'
                # Extract codec and language: "Subtitle (PGS), English"
                codec_match = re.search(r'\(([^)]+)\)', txt)
                if codec_match:
                    codec = codec_match.group(1)
                lang_match = re.search(r'\),\s*([A-Za-z]+)', txt)
                if lang_match:
                    lang = lang_match.group(1)
            elif re.search(r'h264|avc|hevc|h\.264|h\.265|mpeg|vc-1', txt, re.IGNORECASE):
                ttype = 'Video'
                codec = txt.split(',')[0].strip()
            elif re.search(r'pcm|raw|dts|ac3|eac3|e-ac3|dolby|truehd|flac', txt, re.IGNORECASE):
                ttype = 'Audio'
                parts = [p.strip() for p in txt.split(',') if p.strip()]
                if parts:
                    codec = parts[0]
                
                # Check for dual format audio (e.g., "TrueHD/AC3", "DTS-HD MA/DTS")
                dual_format_match = re.search(r'(truehd|dts-hd\s+ma)/(ac3|dts)', txt, re.IGNORECASE)
                has_dual_format = False
                primary_format = None
                secondary_format = None
                
                if dual_format_match:
                    has_dual_format = True
                    primary_format = dual_format_match.group(1).strip()
                    secondary_format = dual_format_match.group(2).strip()
                elif "TrueHD" in txt and "AC3" in txt:
                    # Handle cases like "TrueHD (Atmos), AC3 core"
                    has_dual_format = True
                    primary_format = "TrueHD"
                    secondary_format = "AC3"
                elif "DTS-HD MA" in txt and "DTS" in txt:
                    has_dual_format = True 
                    primary_format = "DTS-HD MA"
                    secondary_format = "DTS"
                
                # Extract channel information
                channel_match = re.search(r'(\d+\.\d+)\s+channels?', txt, re.IGNORECASE)
                if channel_match:
                    channels = channel_match.group(1)
                elif re.search(r'\bstereo\b', txt, re.IGNORECASE):
                    channels = "2.0"
                elif re.search(r'\bmono\b', txt, re.IGNORECASE):
                    channels = "1.0"
                elif re.search(r'\bmulti[-\s]?channel\b', txt, re.IGNORECASE):
                    channels = "multichannel"
                
                # Look for bitrate: "768kbps", "192kbps"
                bitrate_match = re.search(r'(\d+)\s*kbps', txt, re.IGNORECASE)
                if bitrate_match:
                    bitrate = f"{bitrate_match.group(1)}kbps"
                
                # Look for sample rate: "48kHz", "96kHz"
                sample_rate_match = re.search(r'(\d+)\s*kHz', txt, re.IGNORECASE)
                if sample_rate_match:
                    sample_rate = f"{sample_rate_match.group(1)}kHz"
                
                # Look for language in the text
                lang_match = re.search(r'\b(Japanese|English|French|German|Spanish|jpn|eng|fra|ger|spa)\b', txt, re.IGNORECASE)
                if lang_match:
                    lang = lang_match.group(1)
            else:
                # fallback classification
                if re.search(r'kHz|stereo|mono|Hz|channels', txt, re.IGNORECASE):
                    ttype = 'Audio'
                    codec = txt.split(',')[0].strip() if ',' in txt else txt
                    
                    # Extract channel information for fallback audio detection
                    channel_match = re.search(r'(\d+\.\d+)\s+channels?', txt, re.IGNORECASE)
                    if channel_match:
                        channels = channel_match.group(1)
                    elif re.search(r'\bstereo\b', txt, re.IGNORECASE):
                        channels = "2.0"
                    elif re.search(r'\bmono\b', txt, re.IGNORECASE):
                        channels = "1.0"
                    
                    # Look for bitrate and sample rate
                    bitrate_match = re.search(r'(\d+)\s*kbps', txt, re.IGNORECASE)
                    if bitrate_match:
                        bitrate = f"{bitrate_match.group(1)}kbps"
                    
                    sample_rate_match = re.search(r'(\d+)\s*kHz', txt, re.IGNORECASE)
                    if sample_rate_match:
                        sample_rate = f"{sample_rate_match.group(1)}kHz"
                else:
                    ttype = 'Unknown'
                    codec = txt
                    
            current["tracks"].append({
                "type": ttype, 
                "codec": codec, 
                "language": lang,
                "channels": channels,
                "bitrate": bitrate,
                "sample_rate": sample_rate,
                "has_dual_format": has_dual_format if 'has_dual_format' in locals() else False,
                "primary_format": primary_format if 'primary_format' in locals() else None,
                "secondary_format": secondary_format if 'secondary_format' in locals() else None
            })
            i += 1
            continue

        # lines starting with '-' often describe track info in some eac3to outputs
        if ln.strip().startswith('-') and current is not None:
            txt = ln.strip().lstrip('-').strip()
            ttype = None
            codec = None
            lang = None
            channels = None
            bitrate = None
            sample_rate = None

            # classify
            if txt.lower().startswith('chapters'):
                ttype = 'Chapters'
                codec = txt
            elif re.search(r'h264|avc|hevc|h\.264|h\.265|mpeg|vc-1', txt, re.IGNORECASE):
                ttype = 'Video'
                codec = txt.split(',')[0].strip() if ',' in txt else txt
            elif re.search(r'pcm|raw|dts|ac3|eac3|dolby|truehd|flac', txt, re.IGNORECASE):
                ttype = 'Audio'
                parts = [p.strip() for p in txt.split(',') if p.strip()]
                if parts:
                    codec = parts[0]
                
                # Extract audio details for dash-prefix lines
                channel_match = re.search(r'(\d+\.\d+)\s+channels?', txt, re.IGNORECASE)
                if channel_match:
                    channels = channel_match.group(1)
                elif re.search(r'\bstereo\b', txt, re.IGNORECASE):
                    channels = "2.0"
                elif re.search(r'\bmono\b', txt, re.IGNORECASE):
                    channels = "1.0"
                elif re.search(r'\bmulti[-\s]?channel\b', txt, re.IGNORECASE):
                    channels = "multichannel"
                
                bitrate_match = re.search(r'(\d+)\s*kbps', txt, re.IGNORECASE)
                if bitrate_match:
                    bitrate = f"{bitrate_match.group(1)}kbps"
                
                sample_rate_match = re.search(r'(\d+)\s*kHz', txt, re.IGNORECASE)
                if sample_rate_match:
                    sample_rate = f"{sample_rate_match.group(1)}kHz"
            else:
                # fallback: if it contains words like "kHz" or "stereo" treat as Audio
                if re.search(r'kHz|stereo|mono|Hz', txt, re.IGNORECASE):
                    ttype = 'Audio'
                else:
                    ttype = 'Audio'

            parts = [p.strip() for p in txt.split(',') if p.strip()]
            if parts:
                codec = parts[0]
            mlang = re.search(r"\b(Japanese|English|French|German|Spanish|Japanese|jpn|eng|fra|ger|spa)\b", txt, re.IGNORECASE)
            if mlang:
                lang = mlang.group(1)

            current["tracks"].append({
                "type": ttype, 
                "codec": codec, 
                "language": lang,
                "channels": channels,
                "bitrate": bitrate,
                "sample_rate": sample_rate
            })
            i += 1
            continue

        i += 1

    return {"files": files}
