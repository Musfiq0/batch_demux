from PySide6.QtWidgets import QStyledItemDelegate, QComboBox, QStylePainter, QStyleOptionComboBox, QApplication, QStyle
from PySide6.QtCore import Qt, QRect, QPoint
from PySide6.QtGui import QPainter, QPalette, QPolygon


class ComboBoxDelegate(QStyledItemDelegate):
    def __init__(self, items, parent=None):
        super().__init__(parent)
        self.items = items

    def createEditor(self, parent, option, index):
        cb = QComboBox(parent)
        cb.addItems(self.items)
        cb.setEditable(False)
        
        # Better popup handling to prevent instant closing
        cb.view().setMinimumWidth(cb.sizeHint().width())
        cb.showPopup()
        
        return cb

    def setEditorData(self, editor, index):
        value = index.model().data(index, Qt.EditRole) or ""
        i = editor.findText(value)
        if i >= 0:
            editor.setCurrentIndex(i)
        else:
            # If value not found, set to first item or empty
            editor.setCurrentIndex(0)

    def setModelData(self, editor, model, index):
        value = editor.currentText()
        model.setData(index, value, Qt.EditRole)
        
    def updateEditorGeometry(self, editor, option, index):
        # Ensure the dropdown has enough space
        editor.setGeometry(option.rect)

    def paint(self, painter, option, index):
        """Custom paint to show dropdown arrow and improve visibility"""
        if index.column() == 2:  # Format/Extension column
            # Get the text to display
            text = index.model().data(index, Qt.DisplayRole) or ""
            
            # Set background and text colors  
            if option.state & QStyle.State_Selected:
                painter.fillRect(option.rect, option.palette.highlight())
                painter.setPen(option.palette.highlightedText().color())
            else:
                painter.fillRect(option.rect, option.palette.base())
                painter.setPen(option.palette.text().color())
            
            # Draw the text first (most important)
            text_rect = option.rect.adjusted(4, 0, -16, 0)  # Padding on left, space for arrow on right
            painter.drawText(text_rect, Qt.AlignLeft | Qt.AlignVCenter, text)
            
            # Draw dropdown arrow indicator (simple down triangle)
            if text:  # Only show arrow if there's content
                arrow_x = option.rect.right() - 12
                arrow_y = option.rect.center().y()
                
                arrow_points = QPolygon([
                    QPoint(arrow_x - 3, arrow_y - 1),
                    QPoint(arrow_x + 3, arrow_y - 1), 
                    QPoint(arrow_x, arrow_y + 2)
                ])
                
                painter.save()
                painter.setBrush(painter.pen().color())
                painter.drawPolygon(arrow_points)
                painter.restore()
            
        else:
            # Use default painting for other columns
            super().paint(painter, option, index)

    def sizeHint(self, option, index):
        """Provide size hint for combo box appearance"""
        if index.column() == 2:  # Format/Extension column
            size = super().sizeHint(option, index)
            size.setHeight(max(size.height(), 25))  # Minimum height for dropdown arrow visibility
            return size
        return super().sizeHint(option, index)
