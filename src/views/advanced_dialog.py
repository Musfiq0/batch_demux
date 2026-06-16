from PySide6.QtWidgets import QDialog, QVBoxLayout, QTextEdit, QHBoxLayout, QPushButton, QLineEdit, QLabel


class AdvancedOptionsDialog(QDialog):
    """A simple Advanced Options dialog that shows common eac3to flags
    (read-only reference) and lets the user set a custom flags string that
    will be returned to the caller.
    """

    def __init__(self, parent=None, initial_flags: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Advanced eac3to Options")
        self.resize(700, 480)

        layout = QVBoxLayout(self)

        layout.addWidget(QLabel("Common eac3to flags (reference):"))
        self.ref = QTextEdit()
        self.ref.setReadOnly(True)
        # curated summary of commonly used flags from the eac3to documentation
        self.ref.setPlainText(
        """
Common eac3to flags (non-exhaustive reference):

-demux                 : demux main video track and all audio tracks from container
-progressnumbers       : output progress lines friendly to GUIs
-lowPriority           : lower process priority of processing
-shutdown              : shutdown PC after processing finishes
-log="filename.txt"   : write output log to specified filename
-keepDialnorm          : don't remove dialog normalization
-no2ndpass             : disable second-pass processing
-core                  : extract DTS or AC3 core from HD tracks
-down6 / -downDpl / -downStereo : downmix options for multichannel audio
-resampleTo48000       : resample audio to 48000 Hz
-r8brain               : use r8brain resampler instead of default SSRC
-slowdown / -speedup   : apply/reverse PAL speed conversions
-skip2 / -skip3        : skip erroneous sequence headers (VC-1/H264)
-seekToIFrames         : make all H.264 I-frames seekable
-check                 : check EVO/M2TS/TS container cleanliness
-test                  : check external filters & decoders are available
-little / -big         : set PCM endianness for RAW/LPCM
-override              : manually override LPCM parameters (bits/ch/freq)
-normalize             : normalize audio gain
-phaseShift            : shift phase on surround channels when downmixing
-mixlfe                : mix LFE into other channels for downmix
-full                  : output audio as 64-bit floating PCM
-simple                : use simple WAV header instead of extensible
-logdts                : show detailed DTS track info
-dontPatchDts          : disable DTS 16->24 bit patching
-keepPulldown          : keep pulldown flags for video when muxing
-no2ndpass             : skip 2nd pass when encoding

Examples:
eac3to "BDMV_ROOT" 1) 2:out.mkv 3:out.flac -keepDialnorm -progressnumbers
eac3to 00001.m2ts 2:video.h264 3:audio1.thd 5:audio2.eac3

See the official eac3to documentation / Wikibooks page for the full flag list:
https://en.wikibooks.org/wiki/Eac3to/How_to_Use
"""
    )
        layout.addWidget(self.ref)

        layout.addWidget(QLabel("Custom flags to append to generated eac3to commands:"))
        self.custom_edit = QLineEdit(initial_flags)
        self.custom_edit.setPlaceholderText("e.g. -keepDialnorm -progressnumbers -lowPriority")
        layout.addWidget(self.custom_edit)

        btn_row = QHBoxLayout()
        self.ok_btn = QPushButton("OK")
        self.cancel_btn = QPushButton("Cancel")
        self.apply_btn = QPushButton("Apply")
        btn_row.addWidget(self.ok_btn)
        btn_row.addWidget(self.apply_btn)
        btn_row.addWidget(self.cancel_btn)
        layout.addLayout(btn_row)

        self.ok_btn.clicked.connect(self.accept)
        self.cancel_btn.clicked.connect(self.reject)
        self.apply_btn.clicked.connect(self._on_apply)

    def _on_apply(self):
        # apply acts like accept but keeps the dialog open
        self.done(QDialog.Accepted)
