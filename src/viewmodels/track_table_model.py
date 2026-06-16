from typing import List
from PySide6.QtCore import Qt, QAbstractTableModel, QModelIndex
from src.models.entities import Track


class TrackTableModel(QAbstractTableModel):
    HEADERS = [
        "Enabled", "Type", "Codec", "Channels", "Language", "Filename", 
        "Format/Ext", "Target Channels", "Target Bitrate", 
        "Source File", "Full Path", "Encoding Options"
    ]

    def __init__(self, tracks: List[Track] = None):
        super().__init__()
        self._tracks = tracks or []

    def rowCount(self, parent=QModelIndex()):
        return len(self._tracks)

    def columnCount(self, parent=QModelIndex()):
        return len(self.HEADERS)

    def data(self, index: QModelIndex, role=Qt.DisplayRole):
        if not index.isValid() or index.row() >= len(self._tracks):
            return None
            
        try:
            t = self._tracks[index.row()]
            col = index.column()
            
            if role in (Qt.DisplayRole, Qt.EditRole):
                if col == 0:
                    # Enabled column - return None for display (checkbox handled separately)
                    return None
                elif col == 1:
                    return t.type or ""
                elif col == 2:
                    # Show codec
                    return t.codec or ""
                elif col == 3:
                    # Channels column - show channel info with bitrate if available
                    channels_info = []
                    if hasattr(t, 'channels') and t.channels:
                        channels_info.append(t.channels)
                    if hasattr(t, 'bitrate') and t.bitrate:
                        channels_info.append(t.bitrate)
                    if hasattr(t, 'sample_rate') and t.sample_rate:
                        channels_info.append(t.sample_rate)
                    return ", ".join(channels_info) if channels_info else ""
                elif col == 4:
                    return t.language or ""
                elif col == 5:
                    # Filename
                    return t.selected_filename or t.suggested_filename or ""
                elif col == 6:
                    return t.extension or ""
                elif col == 7:
                    # Target Channels column  
                    return getattr(t, 'target_channels', '') or ""
                elif col == 8:
                    # Target Bitrate column
                    return getattr(t, 'target_bitrate', '') or ""
                elif col == 9:
                    # Source File - show just the filename (not full path)
                    import os
                    return os.path.basename(t.source_file) if t.source_file else ""
                elif col == 10:
                    # Full Path - show full path
                    return t.source_file or ""
                elif col == 11:
                    # Encoding Options
                    return getattr(t, 'encoding_options', '') or ""
            
            elif role == Qt.CheckStateRole:
                if col == 0:
                    # Enabled column checkbox - ensure proper state handling
                    return Qt.Checked if getattr(t, 'enabled', True) else Qt.Unchecked
                    
            if role == Qt.ToolTipRole:
                if col == 0:
                    return "Check to include this track in the demux operation"
                elif col == 2:
                    # Codec tooltip
                    return f"Codec: {t.codec or 'Unknown'}"
                elif col == 3:
                    # Channel info tooltip
                    tooltip_parts = []
                    if hasattr(t, 'channels') and t.channels:
                        tooltip_parts.append(f"Channels: {t.channels}")
                    if hasattr(t, 'bitrate') and t.bitrate:
                        tooltip_parts.append(f"Bitrate: {t.bitrate}")
                    if hasattr(t, 'sample_rate') and t.sample_rate:
                        tooltip_parts.append(f"Sample Rate: {t.sample_rate}")
                    return "\n".join(tooltip_parts) if tooltip_parts else "No audio info available"
                elif col == 7:
                    return "Target channel layout for audio conversion"
                elif col == 8:
                    return "Target bitrate for audio conversion"
                elif col == 9:
                    # show full path on hover for Source File column
                    return t.source_file or ""
                elif col == 10:
                    # show full path on hover for Full Path column (same as display)
                    return t.source_file or ""
                elif col == 11:
                    return "Additional encoding parameters for eac3to"
                    
        except Exception as e:
            # Return empty string on error to prevent crashes
            print(f"Warning: Error in TrackTableModel.data: {e}")
            return ""
            
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role != Qt.DisplayRole:
            return None
        if orientation == Qt.Horizontal:
            return self.HEADERS[section]
        return str(section + 1)

    def flags(self, index: QModelIndex):
        if not index.isValid():
            return Qt.NoItemFlags
        base = Qt.ItemIsSelectable | Qt.ItemIsEnabled
        
        col = index.column()
        if col == 0:
            # Enabled column - allow checkbox interaction
            base |= Qt.ItemIsUserCheckable
        elif col in (2, 4, 5, 6, 7, 8, 9, 11):
            # Allow editing: codec, language, filename, extension, target channels, target bitrate, source file, encoding options
            # Channels column (3) and Full Path column (10) are read-only
            base |= Qt.ItemIsEditable
        return base

    def setData(self, index: QModelIndex, value, role=Qt.EditRole):
        if not index.isValid() or index.row() >= len(self._tracks):
            return False
            
        try:
            t = self._tracks[index.row()]
            col = index.column()
            
            if role == Qt.CheckStateRole and col == 0:
                # Handle checkbox state change for enabled column - simplified approach
                new_state = (value == Qt.Checked)
                old_state = t.enabled
                
                # Only change if state is actually different
                if old_state != new_state:
                    t.enabled = new_state
                    print(f"DEBUG: Track {index.row()} enabled state changed from {old_state} to: {new_state}")
                    self.dataChanged.emit(index, index, [Qt.CheckStateRole, Qt.DisplayRole])
                    return True
                return False  # No change needed
                
            elif role == Qt.EditRole:
                if col == 2:
                    t.codec = value
                elif col == 4:
                    old_language = t.language
                    t.language = value
                    # Auto-update filename for audio/subtitle tracks when language changes
                    if not t.selected_filename and old_language != value:
                        track_type = (t.type or "").lower()
                        if track_type.startswith("audio") or track_type.startswith("subtitle"):
                            t.suggested_filename = value or "track"
                            # Emit data changed for filename column too
                            filename_index = self.index(index.row(), 5)
                            self.dataChanged.emit(filename_index, filename_index, [Qt.DisplayRole, Qt.EditRole])
                elif col == 5:
                    t.selected_filename = value
                elif col == 6:
                    t.extension = value
                elif col == 7:
                    # Target channels
                    if not hasattr(t, 'target_channels'):
                        t.target_channels = None  
                    t.target_channels = value
                elif col == 8:
                    # Target bitrate
                    if not hasattr(t, 'target_bitrate'):
                        t.target_bitrate = None
                    t.target_bitrate = value
                elif col == 9:
                    # Source file override
                    t.source_file = value
                elif col == 11:
                    # Encoding options
                    if not hasattr(t, 'encoding_options'):
                        t.encoding_options = None
                    t.encoding_options = value
                
                self.dataChanged.emit(index, index, [Qt.DisplayRole, Qt.EditRole])
                return True
                
        except Exception as e:
            print(f"Warning: Error in TrackTableModel.setData: {e}")
            return False
            
        return False

    def tracks(self):
        """Return the list of tracks."""
        return self._tracks

    def setTracks(self, tracks: List[Track]):
        """Update the tracks and refresh the model."""
        self.beginResetModel()
        self._tracks = tracks or []
        self.endResetModel()

    def addTrack(self, track: Track):
        """Add a new track to the model."""
        self.beginInsertRows(QModelIndex(), len(self._tracks), len(self._tracks))
        self._tracks.append(track)
        self.endInsertRows()

    def removeTrack(self, row: int):
        """Remove a track from the model."""
        if 0 <= row < len(self._tracks):
            self.beginRemoveRows(QModelIndex(), row, row)
            del self._tracks[row]
            self.endRemoveRows()

    def setTracks(self, tracks: List[Track]):
        self.beginResetModel()
        self._tracks = tracks
        self.endResetModel()

    def tracks(self):
        return self._tracks

    def enabled_tracks(self):
        """Return only tracks that are enabled for demuxing."""
        return [track for track in self._tracks if getattr(track, 'enabled', True)]

    def removeRows(self, row: int, count: int, parent=QModelIndex()):
        """Remove tracks from the model."""
        if row < 0 or row >= len(self._tracks) or count <= 0:
            return False
        
        end_row = min(row + count - 1, len(self._tracks) - 1)
        
        self.beginRemoveRows(parent, row, end_row)
        
        # Remove tracks in reverse order to maintain indices
        for i in range(end_row, row - 1, -1):
            if i < len(self._tracks):
                del self._tracks[i]
        
        self.endRemoveRows()
        return True

    def removeTrack(self, track_index: int):
        """Remove a track by its row index."""
        if 0 <= track_index < len(self._tracks):
            return self.removeRows(track_index, 1)
        return False

    def removeSelectedTracks(self, selected_rows: List[int]):
        """Remove multiple tracks by their row indices."""
        if not selected_rows:
            return False
        
        # Sort indices in descending order to remove from bottom up
        sorted_rows = sorted(selected_rows, reverse=True)
        
        for row in sorted_rows:
            if 0 <= row < len(self._tracks):
                self.removeRows(row, 1)
        
        return True
