from .utils import get_role


def role(request):
    """Makes `user_role` ('admin' / 'teacher' / 'student') available in every template."""
    return {"user_role": get_role(request.user)}
