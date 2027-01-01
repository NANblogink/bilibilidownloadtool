# -*- coding: utf-8 -*-
import os
import uuid
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..adapters.business import open_path_in_explorer
from ..animations import SmoothProgressBar
from ..components.buttons import IconButton, ModernButton
from ..components.cards import Divider, ModernCard, StatusPill
from ..components.inputs import SearchInput
from ..components.menus import ModernMenu
from ..components.segmented import ModernSegmentedControl
from ..components.selection import ModernCheckBox
from ..components.states import EmptyStateWidget, ToastManager
from ..components.window_chrome import ModernFramelessWindow
from ..dialogs.common_dialogs import ask_confirm, ask_delete_with_files
from ..theme import COLORS, dp, make_font


_STATUS_META = {
    "pending": ("等待中", "neutral"),
    "queued": ("等待中", "neutral"),
    "waiting": ("等待中", "neutral"),
    "downloading": ("进行中", "brand"),
    "running": ("进行中", "brand"),
    "merging": ("合并中", "brand"),
    "paused": ("已暂停", "warning"),
    "completed": ("已完成", "success"),
    "success": ("已完成", "success"),
    "failed": ("失败", "danger"),
    "error": ("失败", "danger"),
    "cancelled": ("已取消", "neutral"),
}


class _TaskRowWidget(QFrame):
    pauseClicked = pyqtSignal(str)
    resumeClicked = pyqtSignal(str)
    openFolderClicked = pyqtSignal(str)
    deleteClicked = pyqtSignal(str)
    checkedChanged = pyqtSignal(str, bool)

    def __init__(self, task, parent=None):
        super().__init__(parent)
        self.task_id = str(task.get("id") or "")
        self.setObjectName("modernTaskRow")
        self.setStyleSheet(
            f"QFrame#modernTaskRow {{ background-color: #FFFFFF; border: 1px solid {COLORS['border']}; border-radius: {dp(10)}px; }}"
            f"QFrame#modernTaskRow:hover {{ border-color: {COLORS['brand_border']}; }}"
        )

        root = QHBoxLayout(self)
        root.setContentsMargins(dp(12), dp(10), dp(12), dp(10))
        root.setSpacing(dp(12))

        self.check = ModernCheckBox("", checked=False, parent=self)
        self.check.toggled.connect(lambda st: self.checkedChanged.emit(self.task_id, st))
        root.addWidget(self.check)

        mid = QVBoxLayout()
        mid.setContentsMargins(0, 0, 0, 0)
        mid.setSpacing(dp(6))

        top = QHBoxLayout()
        top.setSpacing(dp(8))
        self.title_lbl = QLabel("", self)
        self.title_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.title_lbl.setFont(make_font("button", px=14))
        self.title_lbl.setStyleSheet(f"color: {COLORS['text_primary']};")
        top.addWidget(self.title_lbl, 1)

        self.status_pill = StatusPill("等待中", tone="neutral", parent=self)
        top.addWidget(self.status_pill)
        mid.addLayout(top)

        self.progress = SmoothProgressBar(self)
        self.progress.setRange(0, 1000)
        self.progress.setFixedHeight(dp(5))
        mid.addWidget(self.progress)

        meta = QHBoxLayout()
        meta.setSpacing(dp(12))
        self.meta_lbl = QLabel("", self)
        self.meta_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.meta_lbl.setFont(make_font("small"))
        self.meta_lbl.setStyleSheet(f"color: {COLORS['text_secondary']};")
        meta.addWidget(self.meta_lbl, 1)

        self.pct_lbl = QLabel("0%", self)
        self.pct_lbl.setFont(make_font("small", weight=60))
        self.pct_lbl.setStyleSheet(f"color: {COLORS['text_regular']};")
        meta.addWidget(self.pct_lbl)
        mid.addLayout(meta)

        root.addLayout(mid, 1)

        acts = QHBoxLayout()
        acts.setSpacing(dp(4))
        self.btn_toggle = IconButton("pause", tooltip="暂停 / 继续", size=30, icon_size=15, parent=self)
        self.btn_toggle.clicked.connect(self._on_toggle)
        acts.addWidget(self.btn_toggle)

        self.btn_folder = IconButton("folder_open", tooltip="打开保存目录", size=30, icon_size=15, parent=self)
        self.btn_folder.clicked.connect(lambda: self.openFolderClicked.emit(self.task_id))
        acts.addWidget(self.btn_folder)

        self.btn_del = IconButton("trash", tooltip="删除任务", size=30, icon_size=15, color=COLORS["danger"], parent=self)
        self.btn_del.clicked.connect(lambda: self.deleteClicked.emit(self.task_id))
        acts.addWidget(self.btn_del)
        root.addLayout(acts)

        self._cur_status = ""
        self.update_data(task)

    def _on_toggle(self):
        if self._cur_status in ("downloading", "running", "merging"):
            self.pauseClicked.emit(self.task_id)
        else:
            self.resumeClicked.emit(self.task_id)

    def update_data(self, task):
        self.task = task
        title = str(task.get("title") or task.get("url") or f"任务 {self.task_id}")
        self.title_lbl.setText(title)
        self.title_lbl.setToolTip(title)

        st = str(task.get("status") or "pending").lower()
        self._cur_status = st
        st_text, tone = _STATUS_META.get(st, (st, "neutral"))
        self.status_pill.setText(st_text)
        self.status_pill.set_tone(tone)

        prog = max(0, min(100, float(task.get("progress") or 0)))
        if st in ("completed", "success"):
            prog = 100
        self.progress.setValueSmooth(round(10 * prog))
        self.pct_lbl.setText(f"{prog:.1f}%")

        parts = []
        if st in ("downloading", "running", "merging", "paused", "pending") and task.get("progress_text"):
            parts.append(str(task["progress_text"]))
        elif st in ("completed", "success") and task.get("completion_message"):
            parts.append(str(task["completion_message"]))
        elif task.get("speed"):
            parts.append(str(task["speed"]))
        if task.get("save_path"):
            parts.append(str(task["save_path"]))
        if st in ("failed", "error") and task.get("error_message"):
            parts.append(f"原因：{task['error_message']}")
        self.meta_lbl.setText("  ·  ".join(parts) if parts else "准备中")

        self.meta_lbl.setToolTip(self.meta_lbl.text())
        if st in ("downloading", "running"):
            self.btn_toggle.setVisible(True)
            self.btn_toggle.set_icon("pause")
            self.btn_toggle.setToolTip("暂停任务")
        elif st in ("paused", "failed", "error", "cancelled"):
            self.btn_toggle.setVisible(True)
            self.btn_toggle.set_icon("play")
            self.btn_toggle.setToolTip("继续 / 重试任务")
        else:
            self.btn_toggle.setVisible(False)


class ModernTaskManagerWindow(ModernFramelessWindow):
    def __init__(self, task_manager, parser=None, download_manager=None, config=None, parent=None):
        super().__init__(title="任务管理", icon_name="tasks", show_header=True, parent=parent)
        self.task_manager = task_manager
        self.parser = parser
        self.download_manager = download_manager
        self.config = config
        self._filter_key = "all"
        self._rows = {}  # task_id -> _TaskRowWidget
        self._checked_ids = set()
        self._toast = ToastManager(self)

        self.resize(dp(920), dp(620))
        self.setMinimumSize(dp(720), dp(460))

        body = QWidget(self)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(dp(18), dp(14), dp(18), dp(16))
        lay.setSpacing(dp(12))

        act_row = QHBoxLayout()
        act_row.setSpacing(dp(10))
        self.search = SearchInput(placeholder="搜索任务名称、链接或保存路径...", parent=body)
        self.search.setMinimumWidth(dp(140))
        self.search.setMaximumWidth(dp(380))
        self.search.textChanged.connect(lambda _t: self.refresh_tasks())
        act_row.addWidget(self.search, 1)

        act_row.addStretch(1)

        self.btn_refresh = ModernButton("刷新", role="secondary", icon_name="refresh", height=36, parent=body)
        self.btn_refresh.clicked.connect(self.refresh_tasks)
        act_row.addWidget(self.btn_refresh)

        self.btn_clear_done = ModernButton("清除已完成", role="secondary", height=36, parent=body)
        self.btn_clear_done.setEnabled(False)
        self.btn_clear_done.clicked.connect(self._clear_completed)
        act_row.addWidget(self.btn_clear_done)

        self.btn_batch_del = ModernButton("批量删除", role="danger", icon_name="trash", height=36, parent=body)
        self.btn_batch_del.setEnabled(False)
        self.btn_batch_del.clicked.connect(self._batch_delete)
        act_row.addWidget(self.btn_batch_del)
        lay.addLayout(act_row)

        f_row = QHBoxLayout()
        f_row.setSpacing(dp(10))
        self.seg = ModernSegmentedControl(
            [("all", "全部 0"), ("waiting", "等待中 0"), ("active", "进行中 0"), ("done", "已完成 0"), ("failed", "失败 0")],
            parent=body,
        )
        self.seg.currentKeyChanged.connect(self._on_filter_changed)
        f_row.addWidget(self.seg)
        f_row.addStretch(1)
        lay.addLayout(f_row)

        card = ModernCard(padding=12, spacing=0, parent=body)
        cl = card.content_layout()

        self._stack = QStackedWidget(card)
        self._empty = EmptyStateWidget(
            icon_name="tasks",
            title="暂无下载任务",
            description="在主界面创建下载任务后，可在此查看实时进度、暂停续传或打开目录",
            parent=self._stack,
        )
        self._stack.addWidget(self._empty)

        self._scroll = QScrollArea(self._stack)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._host = QWidget()
        self._list_lay = QVBoxLayout(self._host)
        self._list_lay.setContentsMargins(dp(2), dp(2), dp(4), dp(4))
        self._list_lay.setSpacing(dp(8))
        self._list_lay.addStretch(1)
        self._scroll.setWidget(self._host)
        self._stack.addWidget(self._scroll)

        cl.addWidget(self._stack, 1)
        lay.addWidget(card, 1)
        self.root_layout().addWidget(body, 1)

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self.refresh_tasks)
        if self.download_manager is not None:
            if hasattr(self.download_manager, "episode_progress_updated"):
                self.download_manager.episode_progress_updated.connect(self._on_progress)
            if hasattr(self.download_manager, "task_status_changed"):
                self.download_manager.task_status_changed.connect(self._on_status)
            if hasattr(self.download_manager, "task_added"):
                self.download_manager.task_added.connect(self._on_status)

        self.refresh_tasks()

    def _on_progress(self, task_id, *_):
        if not self.isVisible() or self.task_manager is None:
            return
        row = self._rows.get(str(task_id))
        if row is not None:
            task = self.task_manager.get_task(task_id)
            if task:
                row.update_data(task)

    def _on_status(self, task_id):
        if self.isVisible():
            self.refresh_tasks()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh_tasks()
        if not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._timer.stop()

    def closeEvent(self, event):
        self._timer.stop()
        super().closeEvent(event)

    def _on_filter_changed(self, key):
        self._filter_key = key
        self.refresh_tasks()

    def _matches_filter(self, task):
        st = str(task.get("status") or "pending").lower()
        k = self._filter_key
        if k == "waiting" and st not in ("pending", "queued", "waiting"):
            return False
        if k == "active" and st not in ("downloading", "running", "merging", "paused"):
            return False
        if k == "done" and st not in ("completed", "success"):
            return False
        if k == "failed" and st not in ("failed", "error", "cancelled"):
            return False
        kw = self.search.text().strip().lower()
        if kw:
            hay = f"{task.get('title', '')} {task.get('url', '')} {task.get('save_path', '')}".lower()
            if kw not in hay:
                return False
        return True

    def refresh_tasks(self):
        if self.task_manager is None:
            self._stack.setCurrentWidget(self._empty)
            return
        try:
            tasks = list(self.task_manager.get_all_tasks() or [])
        except Exception:
            tasks = []

        n_total = len(tasks)
        n_wait = sum(1 for t in tasks if str(t.get("status", "pending")).lower() in ("pending", "queued", "waiting"))
        n_active = sum(1 for t in tasks if str(t.get("status", "")).lower() in ("downloading", "running", "merging", "paused"))
        n_done = sum(1 for t in tasks if str(t.get("status", "")).lower() in ("completed", "success"))
        n_fail = sum(1 for t in tasks if str(t.get("status", "")).lower() in ("failed", "error", "cancelled"))
        self.seg.update_labels({
            "all": f"全部 {n_total}",
            "waiting": f"等待中 {n_wait}",
            "active": f"进行中 {n_active}",
            "done": f"已完成 {n_done}",
            "failed": f"失败 {n_fail}",
        })
        self.btn_clear_done.setEnabled(n_done > 0)

        visible = [t for t in reversed(tasks) if self._matches_filter(t)]
        vis_ids = [str(t.get("id") or "") for t in visible]
        vis_set = set(vis_ids)

        for tid in list(self._rows.keys()):
            if tid not in vis_set:
                w = self._rows.pop(tid)
                self._list_lay.removeWidget(w)
                w.deleteLater()

        # Incrementally update or insert rows without resetting scroll bar!
        for idx, task in enumerate(visible):
            tid = str(task.get("id") or "")
            row_w = self._rows.get(tid)
            if row_w is None:
                row_w = _TaskRowWidget(task, parent=self._host)
                row_w.check.setChecked(tid in self._checked_ids)
                row_w.checkedChanged.connect(self._on_row_checked)
                row_w.pauseClicked.connect(self._pause_task)
                row_w.resumeClicked.connect(self._resume_task)
                row_w.openFolderClicked.connect(self._open_folder)
                row_w.deleteClicked.connect(self._delete_single)
                self._rows[tid] = row_w
                self._list_lay.insertWidget(idx, row_w)
            else:
                row_w.update_data(task)

        self._stack.setCurrentWidget(self._scroll if visible else self._empty)
        self._checked_ids &= {str(t.get("id") or "") for t in tasks}
        self.btn_batch_del.setEnabled(bool(self._checked_ids))

    def _on_row_checked(self, tid, checked):
        if checked:
            self._checked_ids.add(tid)
        else:
            self._checked_ids.discard(tid)
        self.btn_batch_del.setEnabled(bool(self._checked_ids))

    def _pause_task(self, tid):
        if self.download_manager:
            try:
                self.download_manager.pause_task(tid)
                self._toast.show("已请求暂停任务", "info")
            except Exception as e:
                self._toast.show(f"暂停失败：{e}", "error")
        self.refresh_tasks()

    def _resume_task(self, tid):
        if self.download_manager:
            try:
                task = self.task_manager.get_task(tid)
                if tid in self.download_manager.paused_tasks:
                    self.download_manager.resume_task(tid)
                    self._toast.show("已恢复任务", "success")
                elif task and task.get("episodes") and task.get("save_path"):
                    # A failed task or an earlier session has no live worker to resume.
                    episodes = []
                    for original in task["episodes"]:
                        if original.get("file_path") and os.path.isfile(original["file_path"]):
                            continue
                        ep = dict(original)
                        for key in ("video_urls", "audio_url", "file_path", "file_size"):
                            ep.pop(key, None)
                        episodes.append(ep)
                    if not episodes:
                        self._toast.show("各集文件均已存在", "info")
                        return
                    params = dict(task, task_id=uuid.uuid4().hex, episodes=episodes)
                    self.download_manager.start_download(params)
                    self._toast.show("已提交重试请求", "info")
                else:
                    self._toast.show("缺少原任务信息，请重新解析链接", "warning")
            except Exception as e:
                self._toast.show(f"恢复失败：{e}", "error")
        self.refresh_tasks()

    def _collect_file_paths(self, task):
        paths = []
        fp = task.get("file_path") or ""
        if fp:
            paths.append(fp)
        for ep in task.get("downloaded_episodes") or []:
            if isinstance(ep, dict) and ep.get("file_path"):
                paths.append(ep["file_path"])
        seen, out = set(), []
        for p in paths:
            ap = os.path.abspath(p)
            if ap not in seen:
                seen.add(ap)
                out.append(ap)
        return out

    def _open_folder(self, tid):
        task = self.task_manager.get_task(tid) if self.task_manager else None
        if not task:
            return
        for fp in self._collect_file_paths(task):
            if os.path.isfile(fp):
                open_path_in_explorer(fp, select_file=True)
                return
        sp = task.get("save_path") or ""
        if sp and os.path.exists(sp):
            open_path_in_explorer(sp, select_file=False)
        else:
            self._toast.show("保存路径不存在或尚未创建", "warning")

    def _remove_task_and_optional_file(self, tid, delete_file=False):
        task = self.task_manager.get_task(tid) if self.task_manager else None
        if self.download_manager:
            try:
                self.download_manager.cancel_task(tid)
            except Exception:
                pass
        if delete_file and task:
            sp = task.get("save_path") or ""
            sp_norm = os.path.normcase(os.path.abspath(sp)) if sp else ""
            for fp in self._collect_file_paths(task):
                # Safety: only remove recorded outputs that actually live inside save_path
                if sp_norm and os.path.normcase(os.path.dirname(fp)) != sp_norm:
                    continue
                if os.path.isfile(fp):
                    try:
                        os.remove(fp)
                    except OSError:
                        pass
        if self.task_manager:
            self.task_manager.delete_task(tid)
        self._checked_ids.discard(tid)

    def _delete_single(self, tid):
        ok, del_file = ask_delete_with_files(self, "删除任务", "确定要删除该下载任务吗？")
        if not ok:
            return
        self._remove_task_and_optional_file(tid, delete_file=del_file)
        self.refresh_tasks()
        self._toast.show("任务已删除" + ("（含本地文件）" if del_file else ""), "success")

    def _batch_delete(self):
        ids = list(self._checked_ids)
        if not ids:
            return
        ok, del_file = ask_delete_with_files(self, "批量删除任务", f"确定要删除选中的 {len(ids)} 个任务吗？")
        if not ok:
            return
        for tid in ids:
            self._remove_task_and_optional_file(tid, delete_file=del_file)
        self.refresh_tasks()
        self._toast.show(f"已删除 {len(ids)} 个任务", "success")

    def _clear_completed(self):
        if not self.task_manager:
            return
        if ask_confirm(self, "清除已完成任务", "确定清除所有已完成的任务记录吗？", "不会删除磁盘上已保存的视频文件。", confirm_text="清除记录"):
            self.task_manager.clear_completed_tasks()
            self.refresh_tasks()
            self._toast.show("已清除已完成任务记录", "success")
