import unittest

from gui.workers.upload_worker import UploadWorker


class UploadWorkerTests(unittest.TestCase):
    def test_completed_service_result_maps_to_existing_file_done_payload(self):
        payload = UploadWorker.service_result_to_file_done({
            "doc_id": 3,
            "status": "completed",
            "message": "成功处理 2 个分块",
        })

        self.assertEqual(payload, (3, "completed", "成功处理 2 个分块"))

    def test_failed_service_result_maps_to_existing_file_done_payload(self):
        payload = UploadWorker.service_result_to_file_done({
            "doc_id": 0,
            "status": "failed",
            "message": "无法提取文本内容",
        })

        self.assertEqual(payload, (0, "failed", "无法提取文本内容"))

    def test_cancelled_service_result_keeps_cancelled_status(self):
        payload = UploadWorker.service_result_to_file_done({
            "doc_id": 0,
            "status": "cancelled",
            "message": "上传任务已取消",
        })

        self.assertEqual(payload, (0, "cancelled", "上传任务已取消"))


if __name__ == "__main__":
    unittest.main()
