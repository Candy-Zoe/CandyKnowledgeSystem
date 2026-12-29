from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QFileDialog, QListWidget, QListWidgetItem, QComboBox,
    QProgressBar, QMessageBox, QSlider, QGroupBox, QFormLayout, QSpinBox, QCheckBox,
    QTableWidget, QTableWidgetItem
)
from PySide6.QtCore import Qt, QThread
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
import config
from core.service_factory import create_knowledge_base_service, create_ingestion_job_service
from gui.workers.upload_worker import UploadWorker


class UploadPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.file_paths = []
        self.worker = None
        self.thread = None
        self.service = None
        self.job_service = None
        self.current_job_id = None
        self.job_items = []
        self.failed_paths = []
        self.init_ui()

    def _get_service(self):
        if self.service is None:
            self.service = create_knowledge_base_service()
        return self.service

    def _get_job_service(self):
        if self.job_service is None:
            self.job_service = create_ingestion_job_service()
        return self.job_service

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        layout.setContentsMargins(24, 24, 24, 24)

        title = QLabel("文件处理中心")
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: #111827;")
        layout.addWidget(title)

        history_row = QHBoxLayout()
        history_row.addWidget(QLabel("处理任务:"))
        self.job_history_combo = QComboBox()
        self.job_history_combo.setMinimumWidth(320)
        self.job_history_combo.addItem("选择历史任务", None)
        self.job_history_combo.currentIndexChanged.connect(self.on_job_history_changed)
        refresh_jobs_btn = QPushButton("刷新任务")
        refresh_jobs_btn.clicked.connect(self.load_job_history)
        history_row.addWidget(self.job_history_combo, 1)
        history_row.addWidget(refresh_jobs_btn)
        history_row.addStretch()
        layout.addLayout(history_row)

        kb_row = QHBoxLayout()
        kb_row.addWidget(QLabel("目标知识库:"))
        self.kb_combo = QComboBox()
        self.kb_combo.setMinimumWidth(200)
        kb_row.addWidget(self.kb_combo)
        kb_row.addStretch()
        layout.addLayout(kb_row)

        # 解析设置
        cpu_group = QGroupBox("解析设置")
        cpu_group.setStyleSheet("""
            QGroupBox {
                border: 1px solid #d1d5db;
                border-radius: 8px;
                margin-top: 8px;
                padding-top: 16px;
                color: #111827;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 4px;
            }
        """)
        cpu_layout = QFormLayout(cpu_group)

        settings = config.load_settings()

        # 页面休眠时间
        self.sleep_spin = QSpinBox()
        self.sleep_spin.setRange(0, 1000)
        self.sleep_spin.setSingleStep(50)
        self.sleep_spin.setValue(settings.get("page_sleep_ms", 0))
        self.sleep_spin.setSuffix(" ms")
        self.sleep_spin.setToolTip("每页处理后暂停时间，值越大越不占 CPU")
        cpu_layout.addRow("页面休眠:", self.sleep_spin)

        self.extract_tables_check = QCheckBox("提取 PDF 表格（较慢）")
        self.extract_tables_check.setChecked(settings.get("extract_pdf_tables", False))
        self.extract_tables_check.setToolTip("默认关闭以提升普通 PDF 导入速度，复杂表格文档可手动开启")
        cpu_layout.addRow("PDF 表格:", self.extract_tables_check)

        # PDF 最大页数
        self.max_pages_spin = QSpinBox()
        self.max_pages_spin.setRange(0, 10000)
        self.max_pages_spin.setSpecialValueText("不限制")
        self.max_pages_spin.setValue(settings.get("max_pdf_pages", 500))
        self.max_pages_spin.setSuffix(" 页")
        self.max_pages_spin.setToolTip("超过此页数的 PDF 只处理前 N 页（0=不限制）")
        cpu_layout.addRow("PDF 最大页数:", self.max_pages_spin)

        # 分块大小
        self.chunk_size_spin = QSpinBox()
        self.chunk_size_spin.setRange(128, 4096)
        self.chunk_size_spin.setSingleStep(128)
        self.chunk_size_spin.setValue(settings.get("chunk_size", config.CHUNK_SIZE))
        self.chunk_size_spin.setSuffix(" token")
        self.chunk_size_spin.setToolTip("解析后的文本按此大小分块，便于关键词定位原文")
        cpu_layout.addRow("分块大小:", self.chunk_size_spin)

        # 分块重叠
        self.chunk_overlap_spin = QSpinBox()
        self.chunk_overlap_spin.setRange(0, 512)
        self.chunk_overlap_spin.setSingleStep(16)
        self.chunk_overlap_spin.setValue(settings.get("chunk_overlap", config.CHUNK_OVERLAP))
        self.chunk_overlap_spin.setSuffix(" token")
        cpu_layout.addRow("分块重叠:", self.chunk_overlap_spin)

        layout.addWidget(cpu_group)

        btn_row = QHBoxLayout()
        self.select_btn = QPushButton("选择文件")
        self.select_btn.clicked.connect(self.select_files)
        self.upload_btn = QPushButton("创建并处理")
        self.upload_btn.clicked.connect(self.start_upload)
        self.upload_btn.setEnabled(False)
        self.pause_btn = QPushButton("暂停")
        self.pause_btn.clicked.connect(self.pause_upload)
        self.pause_btn.setEnabled(False)
        self.resume_btn = QPushButton("继续")
        self.resume_btn.clicked.connect(self.resume_job)
        self.resume_btn.setEnabled(False)
        self.cancel_btn = QPushButton("取消剩余任务")
        self.cancel_btn.clicked.connect(self.cancel_upload)
        self.cancel_btn.setEnabled(False)
        self.retry_btn = QPushButton("重试失败项")
        self.retry_btn.clicked.connect(self.retry_failed)
        self.retry_btn.setEnabled(False)
        self.retry_item_btn = QPushButton("重试选中项")
        self.retry_item_btn.clicked.connect(self.retry_selected_item)
        self.retry_item_btn.setEnabled(False)
        self.delete_job_btn = QPushButton("清理已结束任务")
        self.delete_job_btn.clicked.connect(self.delete_current_job)
        self.delete_job_btn.setEnabled(False)
        btn_row.addWidget(self.select_btn)
        btn_row.addWidget(self.upload_btn)
        btn_row.addWidget(self.pause_btn)
        btn_row.addWidget(self.resume_btn)
        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.retry_btn)
        btn_row.addWidget(self.retry_item_btn)
        btn_row.addWidget(self.delete_job_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        self.file_list = QListWidget()
        self.file_list.setStyleSheet("""
            QListWidget {
                background-color: #ffffff;
                border: 1px solid #d1d5db;
                border-radius: 8px;
                padding: 8px;
            }
            QListWidget::item {
                background-color: #f9fafb;
                border-radius: 6px;
                padding: 8px;
                margin: 2px;
            }
        """)
        layout.addWidget(self.file_list)

        self.job_table = QTableWidget()
        self.job_table.setColumnCount(6)
        self.job_table.setHorizontalHeaderLabels(["文件名", "状态", "进度", "结果/错误", "耗时", "文档 ID"])
        self.job_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.job_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.job_table.horizontalHeader().setStretchLastSection(True)
        self.job_table.setMinimumHeight(180)
        self.job_table.itemSelectionChanged.connect(self._update_retry_item_button)
        layout.addWidget(self.job_table)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        self.status_label = QLabel("")
        self.status_label.setStyleSheet("color: #4b5563; font-size: 12px;")
        layout.addWidget(self.status_label)

        self.result_summary = QLabel("本轮结果：未开始")
        self.result_summary.setStyleSheet("color: #374151; font-size: 12px;")
        layout.addWidget(self.result_summary)

    def showEvent(self, event):
        super().showEvent(event)
        self.load_knowledge_bases()
        self.load_job_history()

    @staticmethod
    def _job_status_text(status):
        return {
            "queued": "排队中",
            "running": "处理中",
            "paused": "已暂停",
            "completed": "已完成",
            "failed": "有失败项",
            "cancelled": "已取消",
            "interrupted": "已中断",
        }.get(status, status or "未知")

    @staticmethod
    def _item_status_text(status):
        return {
            "queued": "排队中",
            "processing": "处理中",
            "completed": "已完成",
            "failed": "失败",
            "skipped": "已跳过",
            "cancelled": "已取消",
        }.get(status, status or "未知")

    def load_job_history(self):
        try:
            job_service = self._get_job_service()
            recover = getattr(job_service, "recover_interrupted_jobs", None)
            if recover:
                recover()
            jobs = job_service.list_jobs(limit=50)
        except Exception:
            jobs = []
        self.job_history_combo.blockSignals(True)
        self.job_history_combo.clear()
        self.job_history_combo.addItem("选择历史任务", None)
        for job in jobs:
            summary = (
                f"任务 #{job['id']} · {self._job_status_text(job.get('status'))} · "
                f"{job.get('completed_items', 0)}/{job.get('total_items', 0)}"
            )
            self.job_history_combo.addItem(summary, job["id"])
        if self.current_job_id:
            index = self.job_history_combo.findData(self.current_job_id)
            if index >= 0:
                self.job_history_combo.setCurrentIndex(index)
        self.job_history_combo.blockSignals(False)

    def on_job_history_changed(self, index):
        job_id = self.job_history_combo.itemData(index)
        if job_id is None:
            return
        self.current_job_id = job_id
        try:
            job = self._get_job_service().get_job(job_id)
            items = self._get_job_service().list_items(job_id)
            self.populate_job_items(items)
            self.update_job_summary(job)
            self._update_job_buttons(job)
        except Exception as exc:
            self.status_label.setText(f"加载任务失败：{exc}")

    def populate_job_items(self, items):
        self.job_items = list(items or [])
        self.job_table.setRowCount(len(self.job_items))
        for row, item in enumerate(self.job_items):
            self.job_table.setItem(row, 0, QTableWidgetItem(item.get("file_name", "")))
            self.job_table.setItem(row, 1, QTableWidgetItem(self._item_status_text(item.get("status"))))
            self.job_table.setItem(row, 2, QTableWidgetItem(f"{int(item.get('progress') or 0)}%"))
            message = item.get("error_message") or item.get("message") or ""
            self.job_table.setItem(row, 3, QTableWidgetItem(message))
            duration = item.get("duration_ms")
            duration_text = f"{int(duration)} ms" if duration is not None else ""
            self.job_table.setItem(row, 4, QTableWidgetItem(duration_text))
            doc_id = item.get("doc_id")
            self.job_table.setItem(row, 5, QTableWidgetItem(str(doc_id) if doc_id else ""))
        self.job_table.resizeColumnsToContents()

    def update_job_summary(self, job):
        if not job:
            return
        self.result_summary.setText(
            "任务 #{id}：{status}，完成 {completed_items}，失败 {failed_items}，跳过 {skipped_items}，取消 {cancelled_items}，共 {total_items}".format(
                id=job.get("id", ""),
                status=self._job_status_text(job.get("status")),
                completed_items=job.get("completed_items", 0),
                failed_items=job.get("failed_items", 0),
                skipped_items=job.get("skipped_items", 0),
                cancelled_items=job.get("cancelled_items", 0),
                total_items=job.get("total_items", 0),
            )
        )

    def _update_job_buttons(self, job=None):
        if job is None and self.current_job_id:
            job = self._get_job_service().get_job(self.current_job_id)
        status = job.get("status") if job else None
        active = status in {"queued", "running"}
        self.pause_btn.setEnabled(status == "running")
        self.resume_btn.setEnabled(status in {"paused", "interrupted"})
        self.cancel_btn.setEnabled(active)
        self.retry_btn.setEnabled(bool(job and job.get("failed_items", 0)))
        self.delete_job_btn.setEnabled(status in {"completed", "failed", "cancelled"})
        self._update_retry_item_button()

    def _update_retry_item_button(self):
        row = self.job_table.currentRow()
        enabled = 0 <= row < len(self.job_items) and self.job_items[row].get("status") == "failed"
        self.retry_item_btn.setEnabled(enabled)

    def _start_job_worker(self, job_id):
        self.upload_btn.setEnabled(False)
        self.select_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.pause_btn.setEnabled(True)
        self.resume_btn.setEnabled(False)
        self.retry_btn.setEnabled(False)
        self.progress_bar.setVisible(True)
        job = self._get_job_service().get_job(job_id) or {}
        self.progress_bar.setMaximum(100)
        self.progress_bar.setValue(0)
        self.worker = UploadWorker([], job_id=job_id, job_service=self._get_job_service())
        self.thread = QThread()
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self.on_progress)
        self.worker.page_progress.connect(self.on_page_progress)
        self.worker.item_status.connect(self.on_item_status)
        self.worker.job_progress.connect(self.on_job_progress)
        self.worker.file_done.connect(self.on_file_done)
        self.worker.results_ready.connect(self.on_results_ready)
        self.worker.all_done.connect(self.on_all_done)
        self.worker.error.connect(self.on_error)
        self.worker.all_done.connect(self.thread.quit)
        self.worker.all_done.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.start()

    def load_knowledge_bases(self):
        self.kb_combo.clear()
        try:
            kbs = self._get_service().list_knowledge_bases()
            for kb in kbs:
                self.kb_combo.addItem(kb["name"], kb["id"])
            if not kbs:
                self.kb_combo.addItem("默认知识库", None)
        except Exception:
            self.kb_combo.addItem("默认知识库", None)

    def _save_settings(self):
        settings = config.load_settings()
        settings["page_sleep_ms"] = self.sleep_spin.value()
        settings["extract_pdf_tables"] = self.extract_tables_check.isChecked()
        settings["max_pdf_pages"] = self.max_pages_spin.value()
        settings["chunk_size"] = self.chunk_size_spin.value()
        settings["chunk_overlap"] = self.chunk_overlap_spin.value()
        config.save_settings(settings)

    def select_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "选择文件", "",
            "所有支持的文件 ("
            "*.pdf *.docx *.doc *.dotx *.dotm *.pptx *.ppt *.potx *.potm *.xlsx *.xls *.xlsm *.xltx *.xlam *.xlsb "
            "*.epub *.rtf *.odt *.ods *.odp *.mht *.mhtml "
            "*.mp3 *.wav *.flac *.aac *.m4a *.ogg *.wma *.opus "
            "*.mp4 *.mkv *.avi *.mov *.wmv *.flv *.webm *.m4v *.3gp "
            "*.srt *.vtt *.ass *.ssa *.sub "
            "*.txt *.md *.html *.htm *.csv *.tsv "
            "*.json *.xml *.yaml *.yml *.toml *.ini *.conf *.cfg *.properties *.log "
            "*.py *.js *.java *.c *.cpp *.h *.hpp *.cs *.go *.rs "
            "*.rb *.php *.swift *.kt *.scala *.r *.m *.mm "
            "*.sql *.sh *.bat *.cmd *.ps1 *.bash *.zsh "
            "*.css *.scss *.sass *.less *.vue *.jsx *.tsx "
            "*.tex *.bib *.rst *.adoc *.org "
            "*.zip "
            "*.jpg *.jpeg *.png *.bmp *.gif *.tiff *.tif *.webp);;"
            "PDF (*.pdf);;"
            "Word (*.docx *.doc *.dotx *.dotm);;"
            "PowerPoint (*.pptx *.ppt *.potx *.potm);;"
            "Excel (*.xlsx *.xls *.xlsm *.xltx *.xlam *.xlsb);;"
            "EPUB (*.epub);;"
            "RTF (*.rtf);;"
            "OpenDocument (*.odt *.ods *.odp);;"
            "MHTML (*.mht *.mhtml);;"
            "音频 (*.mp3 *.wav *.flac *.aac *.m4a *.ogg *.wma *.opus);;"
            "视频 (*.mp4 *.mkv *.avi *.mov *.wmv *.flv *.webm *.m4v *.3gp);;"
            "字幕 (*.srt *.vtt *.ass *.ssa *.sub);;"
            "文本 (*.txt *.md);;"
            "网页 (*.html *.htm);;"
            "数据文件 (*.json *.xml *.yaml *.yml *.toml *.ini *.conf *.cfg *.properties *.log);;"
            "代码文件 (*.py *.js *.java *.c *.cpp *.h *.hpp *.cs *.go *.rs *.rb *.php *.swift *.kt *.scala *.r *.m *.mm *.sql *.sh *.bat *.cmd *.ps1 *.bash *.zsh *.css *.scss *.sass *.less *.vue *.jsx *.tsx *.tex *.bib *.rst *.adoc *.org);;"
            "表格 (*.csv *.tsv);;"
            "压缩包 (*.zip);;"
            "图片OCR (*.jpg *.jpeg *.png *.bmp *.gif *.tiff *.tif *.webp)"
        )
        if files:
            self.file_paths = files
            self.file_list.clear()
            for f in files:
                item = QListWidgetItem(os.path.basename(f))
                self.file_list.addItem(item)
            self.upload_btn.setEnabled(True)
            self.status_label.setText(f"已选择 {len(files)} 个文件")

    def start_upload(self):
        if not self.file_paths:
            return

        self._save_settings()
        kb_id = self.kb_combo.currentData()
        try:
            job = self._get_job_service().create_job(self.file_paths, kb_id=kb_id)
            self.current_job_id = job["id"]
            self.populate_job_items(self._get_job_service().list_items(self.current_job_id))
            self._start_job_worker(self.current_job_id)
            self.load_job_history()
        except Exception as exc:
            self.on_error(str(exc))

    def pause_upload(self):
        if self.worker:
            self.worker.pause()
            self.pause_btn.setEnabled(False)
            self.status_label.setText("已请求暂停，当前文件完成后暂停后续任务")

    def resume_job(self):
        if not self.current_job_id:
            return
        try:
            if self._get_job_service().resume_job(self.current_job_id):
                self._start_job_worker(self.current_job_id)
                self.status_label.setText("任务继续处理中")
        except Exception as exc:
            self.on_error(str(exc))

    def cancel_upload(self):
        if self.worker:
            self.worker.cancel()
            self.cancel_btn.setEnabled(False)
            self.status_label.setText("已请求取消，当前文件完成后将停止剩余任务")

    def on_progress(self, file_idx, percent):
        self.progress_bar.setValue(file_idx * 100 + percent)
        self.status_label.setText(f"正在处理第 {file_idx + 1} 个文件... ({percent}%)")

    def on_page_progress(self, info):
        self.status_label.setText(info)

    def on_job_progress(self, job_id, percent, message):
        if job_id == self.current_job_id:
            self.progress_bar.setValue(percent)
        if message:
            self.status_label.setText(message)

    def on_item_status(self, info):
        item_id = info.get("item_id")
        row = next(
            (index for index, item in enumerate(self.job_items) if item.get("id") == item_id),
            -1,
        )
        if row < 0:
            return
        status = info.get("status", "processing")
        self.job_items[row].update({
            "status": status,
            "progress": info.get("percent", 0),
            "message": info.get("message", ""),
        })
        self.job_table.item(row, 1).setText(self._item_status_text(status))
        self.job_table.item(row, 2).setText(f"{int(info.get('percent', 0))}%")
        self.job_table.item(row, 3).setText(info.get("message", ""))

    def on_file_done(self, doc_id, status, message):
        if status in ("completed", "skipped"):
            self.status_label.setText(f"文档处理完成: {message}")
        else:
            self.status_label.setText(f"处理失败: {message}")

    def on_results_ready(self, results):
        summary = UploadWorker.summarize_results(results)
        self.failed_paths = [
            item.get("file_path")
            for item in results
            if item.get("status") == "failed" and item.get("file_path")
        ]
        self.result_summary.setText(
            "本轮结果：完成 {completed}，失败 {failed}，跳过 {skipped}，取消 {cancelled}".format(**summary)
        )
        self.populate_job_items(results)
        if self.current_job_id:
            self.update_job_summary(self._get_job_service().get_job(self.current_job_id))

    def on_all_done(self):
        job = self._get_job_service().get_job(self.current_job_id) if self.current_job_id else None
        self.upload_btn.setEnabled(True)
        self.select_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.progress_bar.setVisible(False)
        self._update_job_buttons(job)
        if job and job.get("status") in {"paused", "interrupted"}:
            self.status_label.setText("任务已暂停，可点击继续")
        else:
            self.status_label.setText("文件处理任务结束")
            self.file_paths = []
            self.file_list.clear()
        self.load_job_history()

    def retry_failed(self):
        if self.current_job_id:
            try:
                count = self._get_job_service().retry_failed_items(self.current_job_id)
                if count:
                    self.populate_job_items(self._get_job_service().list_items(self.current_job_id))
                    self._start_job_worker(self.current_job_id)
                else:
                    self.status_label.setText("当前任务没有失败项")
            except Exception as exc:
                self.on_error(str(exc))
            return
        if not self.failed_paths:
            return
        self.file_paths = list(self.failed_paths)
        self.file_list.clear()
        for file_path in self.file_paths:
            self.file_list.addItem(QListWidgetItem(os.path.basename(file_path)))
        self.upload_btn.setEnabled(True)
        self.retry_btn.setEnabled(False)
        self.start_upload()

    def retry_selected_item(self):
        row = self.job_table.currentRow()
        if not self.current_job_id or row < 0 or row >= len(self.job_items):
            return
        item = self.job_items[row]
        try:
            if self._get_job_service().retry_item(self.current_job_id, item["id"]):
                self.populate_job_items(self._get_job_service().list_items(self.current_job_id))
                self._start_job_worker(self.current_job_id)
        except Exception as exc:
            self.on_error(str(exc))

    def delete_current_job(self):
        if not self.current_job_id:
            return
        job = self._get_job_service().get_job(self.current_job_id)
        if not job or job.get("status") not in {"completed", "failed", "cancelled"}:
            return
        answer = QMessageBox.question(self, "清理任务", "确定清理当前已结束任务及其文件明细吗？")
        if answer != QMessageBox.Yes:
            return
        try:
            self._get_job_service().delete_finished_job(self.current_job_id)
            self.current_job_id = None
            self.job_items = []
            self.job_table.setRowCount(0)
            self.load_job_history()
            self._update_job_buttons(None)
        except Exception as exc:
            self.on_error(str(exc))

    def on_error(self, msg):
        self.upload_btn.setEnabled(True)
        self.select_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.progress_bar.setVisible(False)
        self.status_label.setText(f"错误: {msg}")
        QMessageBox.warning(self, "上传错误", msg)
