"""领域模板业务文字泄漏校验器（v2.6 三分类语义）。

实现方式：
- 不维护主动白名单，靠"非匹配即放行"语义
- 领域通用词（态势/分系统/作战）→ 不匹配任何拦截规则 → 放行
- 模块类型词（业务模型库/API 网关）→ 不匹配任何拦截规则 → 放行
- 具体答案词（项目专名 XX 平台 / 客户系统名等）→ 命中正则 → 拦截
- 单条 item 长度 > 30 → 视为业务描述（不是标签）→ 拦截
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Literal

logger = logging.getLogger(__name__)

# 注：模板中约定用 X/Y/Z 作为脱敏占位符表示具体项目代号；不覆盖任意大写字母，避免误拦 REST/TCP/OS 等技术缩写
PROJECT_SPECIFIC_PATTERNS = [
    re.compile(r"[XYZ]{1,3}\s*[一-鿿]*(平台|系统|分系统)"),
    re.compile(r"\b[A-Z]{2,}\d{1,3}\b"),
]

# item 单条标签的最大合理字符数（超过则视为业务描述句）
ITEM_MAX_CHARS = 30


@dataclass
class Finding:
    category: Literal["project_specific", "too_long"]
    snippet: str
    reason: str


@dataclass
class ValidationResult:
    valid: bool
    findings: list[Finding] = field(default_factory=list)


def validate_leakage(text: str, *, context: Literal["general", "item"] = "general") -> ValidationResult:
    """对模板或片段做泄漏校验。

    context: general（通用文本）/ item（单条 item 列表元素，强长度限制）
    """
    findings: list[Finding] = []

    if context == "item" and len(text.strip()) > ITEM_MAX_CHARS:
        findings.append(Finding(
            category="too_long",
            snippet=text.strip()[:50],
            reason="item 长度 > 30 字符，疑似业务描述句而非标签",
        ))

    for pat in PROJECT_SPECIFIC_PATTERNS:
        for m in pat.finditer(text):
            findings.append(Finding(
                category="project_specific",
                snippet=m.group(0),
                reason=f"命中项目特征 {pat.pattern}",
            ))

    if findings:
        logger.warning("leakage_validator 发现 %d 个问题：%s", len(findings), [f.snippet for f in findings])

    return ValidationResult(valid=(len(findings) == 0), findings=findings)
