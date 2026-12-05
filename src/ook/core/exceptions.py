class BaseAppException(Exception):
    '''
    Base exception for Ook. status_code is used when the error reaches the web layer.
    '''
    def __init__(self, message: str, status_code: int = 500):
        self.message = message
        self.status_code = status_code
        super().__init__(self.message)

class ResourceNotFoundException(BaseAppException):
    '''
    Raised when a requested item is not found
    '''
    def __init__(self, message: str):
        super().__init__(message, status_code=404)

class ValidationException(BaseAppException):
    '''
    Raised when input validation fails
    '''
    def __init__(self, message: str):
        super().__init__(message, status_code=400)

class UnauthorizedException(BaseAppException):
    '''
    Raised when a user is not logged in or the session is invalid
    '''
    def __init__(self, message: str):
        super().__init__(message, status_code=401)
