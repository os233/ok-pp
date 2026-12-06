from PySide6.QtCore import QObject

from ok import Logger

logger = Logger.get_logger(__name__)


class Globals(QObject):
    """全局单例，任务里用 ``og.my_app`` 取。以后放加载一次就够的东西，比如食谱表、花朵配方。"""

    def __init__(self, exit_event):
        super().__init__()
        self.exit_event = exit_event
