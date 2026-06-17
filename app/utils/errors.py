from fastapi import HTTPException, status

class PermissionDenied(HTTPException):
    """User lacks required permission"""
    def __init__(self, message: str = "Permission denied"):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=message
        )

class NotFound(HTTPException):
    """Resource not found"""
    def __init__(self, resource_type: str, resource_id: str = None):
        message = f"{resource_type} not found"
        if resource_id:
            message += f": {resource_id}"
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=message
        )

class InvalidRequest(HTTPException):
    """Invalid request parameters"""
    def __init__(self, message: str):
        super().__init__(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=message
        )

class UnauthorizedError(HTTPException):
    """Not authenticated or invalid auth"""
    def __init__(self, message: str = "Invalid authentication"):
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=message,
            headers={"WWW-Authenticate": "Bearer"},
        )

class ConflictError(HTTPException):
    """Resource already exists"""
    def __init__(self, message: str):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            detail=message
        )
