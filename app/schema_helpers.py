from app.models import Notice
from app.queries import snippet
from app.schemas import NoticeItem


def to_item(notice: Notice) -> NoticeItem:
    item = NoticeItem.model_validate(notice)
    return item.model_copy(update={"snippet": snippet(notice.content)})
