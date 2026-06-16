"""Custom QListWidget with drag selection support."""

from PySide6.QtWidgets import QListWidget, QListWidgetItem, QRubberBand, QAbstractItemView, QApplication
from PySide6.QtCore import Qt, QRect, QPoint, QSize, Signal
from PySide6.QtGui import QMouseEvent


class DragSelectListWidget(QListWidget):
    """QListWidget with Windows Explorer-style drag selection support."""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self._rubber_band = None
        self._origin = QPoint()
        self._drag_selecting = False
        
    def mousePressEvent(self, event: QMouseEvent):
        """Handle mouse press - start drag selection or normal selection."""
        if event.button() == Qt.LeftButton:
            item = self.itemAt(event.position().toPoint())
            
            # Check if we should start drag selection
            if not item or not (event.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier)):
                # If clicking on empty space or no modifiers, start drag selection
                if not item:
                    self._start_drag_selection(event.position().toPoint())
                    return
                # If clicking on an item without modifiers, handle normally but prepare for drag
                self._origin = event.position().toPoint()
                
        # Handle normal selection
        super().mousePressEvent(event)
        
    def mouseMoveEvent(self, event: QMouseEvent):
        """Handle mouse move - update drag selection if active."""
        if self._drag_selecting and self._rubber_band:
            # Update rubber band selection
            self._update_rubber_band(event.position().toPoint())
        elif event.buttons() & Qt.LeftButton and not self._drag_selecting:
            # Check if we should start drag selection
            if (event.position().toPoint() - self._origin).manhattanLength() > 5:
                item = self.itemAt(self._origin)
                if not item:
                    self._start_drag_selection(self._origin)
                    self._update_rubber_band(event.position().toPoint())
                    return
        
        # Handle normal mouse move
        super().mouseMoveEvent(event)
        
    def mouseReleaseEvent(self, event: QMouseEvent):
        """Handle mouse release - finish drag selection."""
        if self._drag_selecting and self._rubber_band:
            self._finish_drag_selection()
        else:
            super().mouseReleaseEvent(event)
            
    def _start_drag_selection(self, pos: QPoint):
        """Start drag selection at the given position."""
        self._drag_selecting = True
        self._origin = pos
        
        # Create rubber band
        if not self._rubber_band:
            self._rubber_band = QRubberBand(QRubberBand.Rectangle, self)
        
        self._rubber_band.setGeometry(QRect(self._origin, QSize(0, 0)))
        self._rubber_band.show()
        
        # Clear selection if no modifiers
        if not QApplication.keyboardModifiers() & Qt.ControlModifier:
            self.clearSelection()
            
    def _update_rubber_band(self, pos: QPoint):
        """Update rubber band geometry and selection."""
        if not self._rubber_band:
            return
            
        # Update rubber band geometry
        rect = QRect(self._origin, pos).normalized()
        self._rubber_band.setGeometry(rect)
        
        # Update selection based on rubber band
        self._update_selection_from_rubber_band(rect)
        
    def _update_selection_from_rubber_band(self, rect: QRect):
        """Update item selection based on rubber band rectangle."""
        modifiers = QApplication.keyboardModifiers()
        
        for i in range(self.count()):
            item = self.item(i)
            if not item:
                continue
                
            item_rect = self.visualItemRect(item)
            
            if rect.intersects(item_rect):
                if modifiers & Qt.ControlModifier:
                    # Toggle selection with Ctrl
                    item.setSelected(not item.isSelected())
                else:
                    # Add to selection
                    item.setSelected(True)
                    
    def _finish_drag_selection(self):
        """Finish drag selection and clean up."""
        if self._rubber_band:
            self._rubber_band.hide()
            
        self._drag_selecting = False
        
        # Emit selection changed signal
        self.itemSelectionChanged.emit()
