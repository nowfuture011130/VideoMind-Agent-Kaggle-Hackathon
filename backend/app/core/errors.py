class VideoMindError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class MediaValidationError(VideoMindError):
    pass


class DependencyUnavailableError(VideoMindError):
    pass

