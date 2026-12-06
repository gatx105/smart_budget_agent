"""Canonical expense categories and aliases accepted at Tool boundaries."""

from tools.budget_logic import validate_text

CATEGORIES = (
    "餐飲",
    "交通",
    "購物",
    "日用品",
    "娛樂",
    "學習",
    "醫療",
    "居住",
    "其他",
)

TOTAL_BUDGET_CATEGORY = "總預算"

CATEGORY_ALIASES = {
    "餐饮": "餐飲",
    "飲食": "餐飲",
    "饮食": "餐飲",
    "飲食消費": "餐飲",
    "饮食消费": "餐飲",
    "购物": "購物",
    "書籍": "購物",
    "书籍": "購物",
    "電子產品": "購物",
    "电子产品": "購物",
    "娱乐": "娛樂",
    "学习": "學習",
    "課程": "學習",
    "课程": "學習",
    "學費": "學習",
    "学费": "學習",
    "医疗": "醫療",
    "住宿": "居住",
    "房租": "居住",
}


def normalize_category(
    value: str,
    *,
    allow_total_budget: bool = False,
    field_name: str = "消費分類",
) -> str:
    """Map known aliases to canonical categories and reject unknown values."""
    category = validate_text(value, field_name)
    if category == TOTAL_BUDGET_CATEGORY:
        if allow_total_budget:
            return category
    else:
        category = CATEGORY_ALIASES.get(category, category)
        if category in CATEGORIES:
            return category

    allowed = ", ".join(CATEGORIES)
    if allow_total_budget:
        allowed += f", {TOTAL_BUDGET_CATEGORY}"
    raise ValueError(
        f"{field_name}「{value.strip()}」不在支援清單中；請選擇：{allowed}。"
    )


def category_query_values(category: str) -> tuple[str, ...]:
    """Return canonical and legacy spellings that represent one category."""
    canonical = normalize_category(category)
    aliases = tuple(
        alias
        for alias, target in CATEGORY_ALIASES.items()
        if target == canonical
    )
    return (canonical, *aliases)


def canonicalize_stored_category(category: str) -> str:
    """Normalize known legacy labels without rejecting unknown stored values."""
    return CATEGORY_ALIASES.get(category, category)