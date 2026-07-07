"""Utilidad simple de paginación (limit/offset) - buena práctica de servicios REST del curso."""


def paginate(cursor_or_list, page: int, page_size: int, total: int) -> dict:
    return {
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "pages": (total + page_size - 1) // page_size if page_size else 0,
        }
    }


def skip_for(page: int, page_size: int) -> int:
    return (max(page, 1) - 1) * page_size
