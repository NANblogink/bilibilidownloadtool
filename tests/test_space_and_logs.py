import os
import sys
import tempfile
import textwrap
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import _pathsetup
import logger_config as logs
from bilibili_parser import BilibiliParser
from PyQt5 import QtCore, QtGui, QtWidgets


def space_dialog_class():
    # 只执行内嵌对话框类，隔离 ui 模块启动、联网与全局日志初始化。
    source = (ROOT / 'ui.py').read_text('utf8')
    start = source.index('        class ImageLoader', source.index('def _on_show_space_videos_impl'))
    end = source.index('        dialog = SpaceVideosDialog', start)
    scope = {**vars(QtCore), **vars(QtGui), **vars(QtWidgets),
             'scale': int, 'scale_style': str, 'make_resizable': Mock(), '_fit_button_height': Mock()}
    exec(textwrap.dedent(source[start:end]), scope)
    return scope['SpaceVideosDialog']


class SpaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        cls.dialog_class = space_dialog_class()

    def setUp(self):
        self.parent = Mock(config=None)
        self.videos = [dict(bvid=f'BV{i}', title=str(i), play=i) for i in range(4063)]
        self.dialog = self.dialog_class(self.parent, {'mid': '1'}, {'videos': self.videos[:30], 'total': 4543})
        self.addCleanup(self.dialog.reject)

    def test_large_list(self):
        d = self.dialog
        d.table.item(0, 0).setCheckState(QtCore.Qt.Checked)
        d.table.cellWidget(0, d.COL_QUALITY).setCurrentIndex(3)
        start = time.monotonic()
        d._on_load_finished(dict(videos=self.videos, total=4543, missing_pages=[64, 65]), True)
        self.assertLess(time.monotonic() - start, 5)
        self.assertEqual(d.table.rowCount(), 30)
        self.assertEqual(d.page_number.maximum(), 136)
        d.next_btn.click()
        self.assertEqual(d.table.item(0, 1).text(), "31")
        d.page_number.setValue(136)
        self.assertEqual(d.table.rowCount(), 13)
        d.table.item(12, 0).setCheckState(QtCore.Qt.Checked)
        d.quality_combo.setCurrentIndex(2)
        d._apply_to_selected()
        d._download_selected()
        videos = self.parent.download_space_videos.call_args.args[0]
        self.assertEqual([(v['bvid'], v['_row_qn']) for v in videos], [('BV0', 32), ('BV4062', 64)])
        d._collect_sort_conditions = lambda: [('play', True)]
        d._apply_sort()
        self.assertEqual(d.videos[0]['bvid'], 'BV4062')
        self.assertEqual(d.table.cellWidget(0, d.COL_QUALITY).currentData(), 64)
        d._reset_sort()
        self.assertEqual(d.table.cellWidget(0, d.COL_QUALITY).currentData(), 32)
        d._set_all_rows_checked(True)
        self.assertEqual(len(d.get_selected_videos()), 4063)
        d._set_all_rows_checked(False)
        self.assertFalse(d.get_selected_videos())

    def test_retry_missing_page(self):
        d = self.dialog
        d._on_load_finished(dict(videos=self.videos[:60], total=90, missing_pages=[2]), True)
        d._on_load_finished(dict(success=False, error='限流'), False)
        self.assertEqual(d._missing_pages, [2])
        self.assertEqual(len(d.videos), 60)
        self.parent.parser.get_space_videos_page.return_value = dict(success=True, videos=self.videos[60:90], total=90)
        d._start_load(False)
        deadline = time.monotonic() + 3
        while d.loaders and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.005)
        self.assertFalse(d.loaders)
        self.parent.parser.get_space_videos_page.assert_called_once_with('1', page=2, ps=30)
        self.assertEqual(len(d.videos), 90)
        self.assertFalse(d._missing_pages)
        self.assertTrue(d.load_more_btn.isHidden())


class ParserTests(unittest.TestCase):
    def setUp(self):
        self.parser = BilibiliParser.__new__(BilibiliParser)
        self.parser.cookies = {'SESSDATA': 'test'}
        self.parser.config = Mock()
        self.parser.user_info = {'success': True}

    def test_transient_errors(self):
        for result in [(False, {'error': 'HTTP 412'}), (False, {'code': -799}), (True, {'code': 0, 'data': {}})]:
            self.parser._api_request = Mock(return_value=result)
            info = self.parser.get_user_info(force_refresh=True)
            self.assertFalse(info['success'])
            self.assertFalse(info.get('login_expired'))
            self.assertTrue(self.parser.user_info['success'])

    def test_expired(self):
        for result in [(False, {'code': -101}), (True, {'code': 0, 'data': {'isLogin': False}})]:
            self.parser.user_info = {'success': True}
            self.parser._api_request = Mock(return_value=result)
            self.assertTrue(self.parser.get_user_info(force_refresh=True)['login_expired'])
            self.assertIsNone(self.parser.user_info)

    def test_partial_response(self):
        def page(mid, p, *args, **kwargs):
            if p == 2:
                return False, {'error': '限流'}
            return True, {'data': {'list': {'vlist': [{'bvid': str(p)}]}, 'page': {'count': 3}}}
        self.parser._request_space_videos_web = page
        self.parser._parse_space_video_item = lambda item: item
        with patch('time.sleep'):
            result = self.parser.get_space_videos(1, ps=1, load_all=True)
        self.assertEqual(result['missing_pages'], [2])
        self.assertEqual([v['bvid'] for v in result['videos']], ['1', '3'])


class LogTests(unittest.TestCase):
    def test_package_identity(self):
        import ctypes

        def identify(length, name):
            name.value = family
            return 0

        with patch.object(logs, 'IS_WINDOWS', True), patch.object(sys, 'frozen', True, create=True), \
                patch.dict(os.environ, LOCALAPPDATA='local'), patch.object(ctypes, 'windll', create=True) as dll:
            dll.kernel32.GetCurrentPackageFamilyName.side_effect = identify
            family = 'HostApplication_example'
            self.assertIsNone(logs._package_root())
            family = '80F5BBD6.B_example'
            self.assertEqual(logs._package_root(), Path('local/Packages') / family)

    def test_clipboard_requires_file(self):
        with patch.object(QtWidgets.QApplication, 'instance') as instance:
            app = instance.return_value
            app.thread.return_value = QtCore.QThread.currentThread()
            clipboard = app.clipboard.return_value
            clipboard.mimeData.return_value.urls.return_value = []
            self.assertFalse(logs._copy_path_to_clipboard(str(ROOT / 'ui.py')))
            clipboard.mimeData.return_value = clipboard.setMimeData.call_args.args[0]
            self.assertTrue(logs._copy_path_to_clipboard(str(ROOT / 'ui.py')))
            clipboard.setText.assert_not_called()

    def test_unwritable_log_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            blocked = Path(tmp) / 'blocked'
            blocked.write_text('file')
            with patch.object(logs, 'LOG_DIR', str(blocked)), patch.object(Path, 'home', return_value=Path(tmp)):
                handler = logs._open_log_handler()
                try:
                    self.assertEqual(Path(logs.get_log_dir()), Path(tmp) / 'BilibiliDownloadTool/log')
                    self.assertTrue(Path(handler.baseFilename).is_file())
                finally:
                    handler.close()

    def test_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            current = root / 'LocalState/log'
            old = root / 'LocalCache/Roaming/BilibiliDownloadTool/log'
            current.mkdir(parents=True)
            old.mkdir(parents=True)
            target = root / '导出.zip'
            with patch.object(logs, 'LOG_DIR', str(current)), patch.object(logs, '_PACKAGE_ROOT', root):
                self.assertIsNone(logs.package_logs(target))
                (current / '2026-12-25.log').write_text("SESSDATA=secret\nhttps://host/a?token=secret\n", 'utf8')
                (old / '2026-12-25.log').write_text("旧记录", 'utf8')
                (current / 'bilidown_startup_error.log').write_text("QtWidgets", 'utf8')
                (current / 'cookie.txt').write_text("secret")
                self.assertEqual(logs.package_logs(target), str(target))
                with zipfile.ZipFile(target) as archive:
                    self.assertIsNone(archive.testzip())
                    self.assertEqual(len(archive.namelist()), 3)
                    self.assertNotIn(b'secret', archive.read('logs/2026-12-25.log'))
                    self.assertEqual(archive.read('logs/previous/2026-12-25.log').decode(), '旧记录')
                    self.assertEqual(archive.read('logs/bilidown_startup_error.log'), b'QtWidgets')
                with patch.object(logs.os, 'replace', side_effect=PermissionError):
                    self.assertRaises(PermissionError, logs.package_logs, target)
                self.assertTrue(zipfile.is_zipfile(target))


if __name__ == '__main__':
    unittest.main()
