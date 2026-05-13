class SessionNotFound(Exception):
    """session 不存在或不属于该用户"""


class UnauthorizedAccess(Exception):
    """当前用户无权操作此 session"""
