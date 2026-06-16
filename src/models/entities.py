from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Track:
    index: int
    type: str  # Video/Audio/Subtitle/Chapter
    codec: Optional[str] = None
    language: Optional[str] = None
    source_file: Optional[str] = None
    suggested_filename: Optional[str] = None
    selected_filename: Optional[str] = None
    extension: Optional[str] = None
    enabled: bool = True  # Whether this track should be demuxed
    channels: Optional[str] = None  # Channel information like "7.1", "stereo", "mono"
    bitrate: Optional[str] = None   # Bitrate information like "768kbps"
    sample_rate: Optional[str] = None  # Sample rate like "48kHz"
    
    # Advanced audio processing options
    target_format: Optional[str] = None  # Target format for conversion (e.g., "ac3", "flac", "wav")
    target_channels: Optional[str] = None  # Target channel layout (e.g., "stereo", "5.1", "7.1")
    target_bitrate: Optional[str] = None  # Target bitrate for lossy formats
    target_sample_rate: Optional[str] = None  # Target sample rate
    encoding_options: Optional[str] = None  # Additional eac3to encoding parameters


@dataclass
class Playlist:
    path: str
    name: str
    volume: Optional[str] = None
    m2ts_files: List[str] = field(default_factory=list)
    # New fields for playlist number-based workflow
    playlist_number: Optional[int] = None  # The playlist index (1, 2, 3, etc.)
    source_folder: Optional[str] = None    # BDMV root folder path
    track_count: Optional[int] = None      # Number of tracks for filtering
    duration: Optional[str] = None         # Duration for filtering main content


@dataclass
class Job:
    tracks: List[Track]
    command: str
    output_files: List[str] = field(default_factory=list)
