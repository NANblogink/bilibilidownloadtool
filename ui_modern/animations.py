# -*- coding: utf-8 -*-
from PyQt5.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QVariantAnimation,
    Qt,
)
from PyQt5.QtGui import QColor, QPainter
from PyQt5.QtWidgets import (
    QGraphicsOpacityEffect,
    QProgressBar,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .theme import COLORS, animations_enabled, dp


class AnimationConfig:
    BTN_HOVER_MS = 120
    BTN_PRESS_MS = 95
    INPUT_FOCUS_MS = 135
    CHECK_TOGGLE_MS = 150
    SWITCH_MS = 165
    COMBO_MS = 150
    NAV_INDICATOR_MS = 200
    SEGMENTED_MS = 180
    SUBTAB_UNDERLINE_MS = 185
    SUBTAB_CONTENT_MS = 180
    LOGIN_TAB_MS = 180
    PAGE_TRANSITION_MS = 200
    DIALOG_SHOW_MS = 180
    DIALOG_CLOSE_MS = 140
    COLLAPSE_MS = 200
    PROGRESS_MS = 185
    TOAST_MS = 175

    EASE_OUT = QEasingCurve.OutCubic
    EASE_IN_OUT = QEasingCurve.InOutCubic


def _safe_stop_anim(anim, delete=False):
    if anim is None:
        return
    try:
        anim.stop()
        if delete:
            anim.deleteLater()
    except RuntimeError:
        pass
    except Exception:
        pass


def animate_opacity(widget, start=0.0, end=1.0, duration=170, on_finished=None):
    prev = getattr(widget, "_modern_fade_anim", None)
    _safe_stop_anim(prev, delete=True)
    widget._modern_fade_anim = None

    if not animations_enabled() or duration <= 0:
        try:
            widget.setGraphicsEffect(None)
        except Exception:
            pass
        if on_finished:
            on_finished()
        return None

    eff = QGraphicsOpacityEffect(widget)
    eff.setOpacity(float(start))
    widget.setGraphicsEffect(eff)
    anim = QPropertyAnimation(eff, b"opacity", widget)
    anim.setDuration(int(duration))
    anim.setStartValue(float(start))
    anim.setEndValue(float(end))
    anim.setEasingCurve(AnimationConfig.EASE_OUT)

    def _done():
        if getattr(widget, "_modern_fade_anim", None) is anim:
            widget._modern_fade_anim = None
        if end >= 0.99:
            try:
                widget.setGraphicsEffect(None)
            except Exception:
                pass
        try:
            anim.deleteLater()
        except Exception:
            pass
        if on_finished:
            on_finished()

    anim.finished.connect(_done)
    widget._modern_fade_anim = anim
    anim.start()
    return anim


def animate_window_fade_in(window, duration=None):
    dur = AnimationConfig.DIALOG_SHOW_MS if duration is None else int(duration)
    prev = getattr(window, "_modern_win_fade", None)
    _safe_stop_anim(prev, delete=True)
    window._modern_win_fade = None

    if not animations_enabled() or dur <= 0:
        try:
            window.setWindowOpacity(1.0)
        except Exception:
            pass
        return None

    try:
        window.setWindowOpacity(0.0)
    except Exception:
        return None
    anim = QPropertyAnimation(window, b"windowOpacity", window)
    anim.setDuration(dur)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(AnimationConfig.EASE_OUT)

    def _done():
        if getattr(window, "_modern_win_fade", None) is anim:
            window._modern_win_fade = None
        try:
            window.setWindowOpacity(1.0)
        except Exception:
            pass
        try:
            anim.deleteLater()
        except Exception:
            pass

    anim.finished.connect(_done)
    window._modern_win_fade = anim
    anim.start()
    return anim


class _SurfaceVeilOverlay(QWidget):
    def __init__(self, parent, bg_color=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self._base_color = QColor(bg_color or COLORS["bg"])
        self._alpha = 0
        self.hide()

    def set_base_color(self, bg_color):
        self._base_color = QColor(bg_color) if not isinstance(bg_color, QColor) else bg_color

    def set_alpha(self, alpha):
        a = max(0, min(255, int(alpha)))
        if a != self._alpha:
            self._alpha = a
            self.update()

    def paintEvent(self, event):
        if self._alpha <= 0:
            return
        painter = QPainter(self)
        c = QColor(self._base_color)
        c.setAlpha(self._alpha)
        painter.fillRect(event.rect(), c)
        painter.end()


class AnimatedPageStack(QStackedWidget):
    """Animate the live page to avoid capturing blank frames."""

    def __init__(
        self,
        parent=None,
        duration=None,
        orientation="vertical",
        slide_px=10,
        bg_color=None,
    ):
        super().__init__(parent)
        self._anim_duration = (
            AnimationConfig.PAGE_TRANSITION_MS if duration is None else int(duration)
        )
        self._orientation = orientation
        self._slide_px = dp(slide_px)
        self._bg_color = bg_color or COLORS["bg"]
        self._transition_progress = 1.0
        self._animating = False
        self._direction = 1
        self._active_slide_widget = None

        self._overlay = _SurfaceVeilOverlay(self, bg_color=self._bg_color)

        self._anim = QVariantAnimation(self)
        self._anim.setEasingCurve(AnimationConfig.EASE_OUT)
        self._anim.valueChanged.connect(self._on_anim_value)
        self._anim.finished.connect(self._on_anim_finished)

    def set_transition_style(self, duration=None, orientation=None, slide_px=None, bg_color=None):
        if duration is not None:
            self._anim_duration = int(duration)
        if orientation is not None:
            self._orientation = orientation
        if slide_px is not None:
            self._slide_px = dp(slide_px)
        if bg_color is not None:
            self._bg_color = bg_color
            self._overlay.set_base_color(bg_color)

    def is_animating(self):
        return self._animating

    def transition_progress(self):
        return self._transition_progress

    def _reset_slide_widget(self):
        w = self._active_slide_widget
        self._active_slide_widget = None
        if w is not None:
            try:
                if w.pos() != QPoint(0, 0):
                    w.move(0, 0)
            except RuntimeError:
                pass
            except Exception:
                pass

    def _cancel_transition(self):
        was_running = self._animating or self._anim.state() == QVariantAnimation.Running
        self._animating = False
        if self._anim.state() == QVariantAnimation.Running:
            self._anim.blockSignals(True)
            self._anim.stop()
            self._anim.blockSignals(False)
        self._reset_slide_widget()
        self._overlay.set_alpha(0)
        self._overlay.hide()
        self._transition_progress = 1.0
        if was_running:
            self._ensure_visibility_invariant()

    def _ensure_visibility_invariant(self):
        cur = self.currentWidget()
        for i in range(self.count()):
            w = self.widget(i)
            if w is None:
                continue
            if w is cur:
                if w.pos() != QPoint(0, 0):
                    w.move(0, 0)
                if not w.isVisible():
                    w.show()
                if w.graphicsEffect() is not None:
                    w.setGraphicsEffect(None)
            else:
                if w.pos() != QPoint(0, 0):
                    w.move(0, 0)
                if w.isVisible():
                    w.hide()

    def _apply_frame(self, progress):
        p = max(0.0, min(1.0, float(progress)))
        self._transition_progress = p
        w = self._active_slide_widget
        if w is not None:
            offset = int(round(self._direction * self._slide_px * (1.0 - p)))
            if self._orientation == "horizontal":
                w.move(offset, 0)
            else:
                w.move(0, offset)
        alpha = int(round(85.0 * (1.0 - p)))
        self._overlay.set_alpha(alpha)

    def _on_anim_value(self, val):
        if not self._animating:
            return
        self._apply_frame(val)

    def _on_anim_finished(self):
        self._animating = False
        self._transition_progress = 1.0
        self._reset_slide_widget()
        self._overlay.set_alpha(0)
        self._overlay.hide()
        self._ensure_visibility_invariant()

    def setCurrentIndex(self, index):
        self._cancel_transition()
        super().setCurrentIndex(index)

    def setCurrentWidget(self, widget):
        self._cancel_transition()
        super().setCurrentWidget(widget)

    def switch_to(self, index, animate=True):
        if index < 0 or index >= self.count():
            return
        old_idx = self.currentIndex()
        if index == old_idx and not self._animating:
            return

        if self._animating or self._anim.state() == QVariantAnimation.Running:
            self._cancel_transition()

        can_animate = (
            animate
            and animations_enabled()
            and self._anim_duration > 0
            and self.isVisible()
            and self.width() > 24
            and self.height() > 24
            and old_idx >= 0
        )

        direction = 1 if index >= old_idx else -1
        super().setCurrentIndex(index)
        new_w = self.currentWidget()

        if not can_animate or new_w is None:
            self._ensure_visibility_invariant()
            return

        if new_w.size() != self.size():
            new_w.resize(self.size())

        self._direction = direction
        self._active_slide_widget = new_w
        self._overlay.setGeometry(self.rect())
        self._apply_frame(0.0)
        self._overlay.show()
        self._overlay.raise_()

        self._animating = True
        self._anim.setDuration(self._anim_duration)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()

    def resizeEvent(self, event):
        if self._animating:
            self._cancel_transition()
        super().resizeEvent(event)
        if self._overlay.isVisible():
            self._overlay.setGeometry(self.rect())

    def hideEvent(self, event):
        if self._animating:
            self._cancel_transition()
        super().hideEvent(event)


AnimatedStackedWidget = AnimatedPageStack


class CollapsibleContainer(QWidget):
    def __init__(self, expanded_height=148, duration=None, parent=None):
        super().__init__(parent)
        self._target_h = dp(expanded_height)
        self._expanded = False
        self._duration = AnimationConfig.COLLAPSE_MS if duration is None else int(duration)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMaximumHeight(0)
        self.setVisible(False)

        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(0)

        self._anim = QPropertyAnimation(self, b"maximumHeight", self)
        self._anim.setEasingCurve(AnimationConfig.EASE_OUT)
        self._anim.finished.connect(self._on_finished)

    def content_layout(self):
        return self._lay

    def set_expanded_height(self, px_height):
        self._target_h = max(dp(48), dp(px_height))
        if self._expanded and self._anim.state() != QPropertyAnimation.Running:
            self.setMaximumHeight(self._target_h)

    def is_expanded(self):
        return self._expanded

    def set_expanded(self, expanded, animate=True):
        want = bool(expanded)
        if want == self._expanded and self._anim.state() != QPropertyAnimation.Running:
            return
        self._expanded = want
        if self._anim.state() == QPropertyAnimation.Running:
            self._anim.stop()

        if want:
            self.setVisible(True)

        if not animate or not animations_enabled() or self._duration <= 0:
            self.setMaximumHeight(self._target_h if want else 0)
            self.setVisible(want)
            return

        start_h = self.maximumHeight()
        if start_h > self._target_h:
            start_h = self.height() if self.isVisible() else 0
        end_h = self._target_h if want else 0
        self._anim.setDuration(self._duration)
        self._anim.setStartValue(int(start_h))
        self._anim.setEndValue(int(end_h))
        self._anim.start()

    def _on_finished(self):
        if not self._expanded:
            self.setVisible(False)


class SmoothProgressBar(QProgressBar):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setRange(0, 100)
        self.setTextVisible(False)
        self._anim = QPropertyAnimation(self, b"value", self)
        self._anim.setDuration(AnimationConfig.PROGRESS_MS)
        self._anim.setEasingCurve(AnimationConfig.EASE_OUT)

    def setValueSmooth(self, value):
        target = max(self.minimum(), min(self.maximum(), int(value)))
        cur = self.value()
        if self._anim.state() == QPropertyAnimation.Running:
            self._anim.stop()
        if not animations_enabled() or abs(target - cur) <= 1 or target < cur:
            super().setValue(target)
            return
        self._anim.setStartValue(cur)
        self._anim.setEndValue(target)
        self._anim.start()
