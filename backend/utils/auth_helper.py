def get_authenticated_user_id(request):
    """Use the identity already verified by DRF, never a client-supplied ID."""
    user = getattr(request, "user", None)
    return user.id if user and user.is_authenticated else None
