
import os
import json
import time
import threading
from datetime import datetime

class TaskManager:
    def __init__(self):
        from config import _get_app_dir
        self.tasks_file = os.path.join(_get_app_dir(), "download_tasks.json")
        self._save_lock = threading.RLock()
        self._progress_lock = threading.Lock()
        self._flush_timer = None
        self.tasks = self._load_tasks()

    def _load_tasks(self):
        if os.path.exists(self.tasks_file):
            try:
                file_size = os.path.getsize(self.tasks_file)
                if file_size > 1024 * 1024:
                    print(f"任务文件过大 ({file_size/1024/1024:.2f}MB)，可能导致加载缓慢")
                
                with open(self.tasks_file, 'r', encoding='utf-8', errors='ignore') as f:
                    tasks = json.load(f)
                    
                    max_tasks = 100
                    if len(tasks) > max_tasks:
                        print(f"任务数量过多 ({len(tasks)}个)，只加载最近的{max_tasks}个任务")
                        tasks = tasks[-max_tasks:]
                    
                    for task in tasks:
                        if task.get("status") == "downloading":
                            task["status"] = "failed"
                            task["error_message"] = "异常中断"
                    
                    self.tasks = tasks
                    if any(task.get("status") == "failed" for task in tasks):
                        self.save_tasks()
                    print(f"成功加载{len(tasks)}个任务")
                    return tasks
            except Exception as e:
                print(f"加载任务文件失败：{str(e)}")
                self.tasks = []
                return []
        else:
            self.tasks = []
            return []

    def save_tasks(self):
        with self._save_lock:
            with self._progress_lock:
                timer = self._flush_timer
                self._flush_timer = None
                if timer is not None:
                    timer.cancel()
                return self._write_tasks()

    def _clean(self, obj):
        if isinstance(obj, dict):
            return {str(k): self._clean(v) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return [self._clean(item) for item in obj]
        return obj

    def _write_tasks(self):
        tmp_file = self.tasks_file + ".tmp"
        try:
            with open(tmp_file, 'w', encoding='utf-8') as f:
                json.dump(self._clean(self.tasks), f, ensure_ascii=False, indent=4, default=str)
            os.replace(tmp_file, self.tasks_file)
            return True
        except Exception as e:
            print(f"保存任务文件失败：{str(e)}")
            try:
                if os.path.exists(tmp_file):
                    os.remove(tmp_file)
            except Exception:
                pass
            return False

    def _flush_progress(self):
        with self._progress_lock:
            self._flush_timer = None
        self.save_tasks()

    def add_task(self, task_info):
        task = {
            "id": task_info["id"],  
            "url": task_info.get("url", ""),
            "title": task_info.get("title", ""),
            "save_path": task_info.get("save_path", ""),
            "save_path_base": task_info.get("save_path_base", ""),
            "progress": task_info.get("progress", 0),
            "status": task_info.get("status", "pending"),  
            "error_message": task_info.get("error_message", ""),
            "video_info": task_info.get("video_info", {}),
            "qn": task_info.get("qn", ""),
            "episodes": task_info.get("episodes", []),
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
            "downloaded_episodes": task_info.get("downloaded_episodes", []),
            "temp_files": task_info.get("temp_files", []),
            "download_video": task_info.get("download_video", True),
            "download_danmaku": task_info.get("download_danmaku", False),
            "danmaku_format": task_info.get("danmaku_format", "XML"),
            **{key: task_info[key] for key in (
                "download_content_type", "download_cover", "download_subtitle", "video_format",
                "audio_format", "audio_quality", "video_process_mode", "video_output_codec",
            ) if key in task_info},
        }
        tid = task.get("id")
        with self._save_lock:
            existing = self.get_task(tid)
            if existing is not None:
                created = existing.get("created_at")
                existing.update(task)
                if created:
                    existing["created_at"] = created
                existing["updated_at"] = datetime.now().isoformat()
                task = existing
            else:
                self.tasks.append(task)
            self.save_tasks()
        return task

    def update_task(self, task_id, updates):
        with self._save_lock:
            for task in self.tasks:
                if str(task.get("id")) == str(task_id):
                    task.update(updates)
                    task["updated_at"] = datetime.now().isoformat()
                    self.save_tasks()
                    return True
            return False

    def get_task(self, task_id):
        for task in self.tasks:
            if str(task.get("id")) == str(task_id):
                return task
        return None

    def get_all_tasks(self):
        return self.tasks

    def get_tasks_by_status(self, status):
        return [task for task in self.tasks if task.get("status") == status]

    def delete_task(self, task_id):
        with self._save_lock:
            self.tasks = [task for task in self.tasks if str(task.get("id")) != str(task_id)]
            self.save_tasks()
        return True

    def clear_completed_tasks(self):
        with self._save_lock:
            self.tasks = [task for task in self.tasks if task.get("status") != "completed"]
            self.save_tasks()
        return True

    def update_task_progress(self, task_id, progress, detail=None):
        try:
            progress = round(float(progress), 2)
        except (TypeError, ValueError):
            progress = 0.0
        with self._progress_lock:
            found = False
            for task in self.tasks:
                if str(task.get("id")) == str(task_id):
                    task["progress"] = progress
                    if detail is not None:
                        task["progress_text"] = detail
                    task["updated_at"] = datetime.now().isoformat()
                    found = True
                    break
            if not found:
                return False
            if self._flush_timer is None:
                timer = threading.Timer(5.0, self._flush_progress)
                timer.daemon = True
                self._flush_timer = timer
                timer.start()
            return True

    def update_task_status(self, task_id, status, error_message="", task_data=None):
        updates = {"status": status, "progress_text": ""}

        if error_message and status == "failed":
            updates["error_message"] = error_message
        elif status == "completed":
            updates["completion_message"] = error_message if error_message else ""
            updates["error_message"] = ""
        elif status in ("downloading", "pending", "paused", "cancelled"):
            updates["error_message"] = error_message if error_message else ""
        if status == "paused" and error_message:
            updates["progress_text"] = error_message
        if task_data:
            updates.update(task_data)
        return self.update_task(task_id, updates)
