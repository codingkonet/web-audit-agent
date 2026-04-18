from .broken_links import BrokenLinksAuditor
from .seo import SEOAuditor
from .performance import PerformanceAuditor
from .accessibility import AccessibilityAuditor
from .security import SecurityAuditor
from .html_validity import HTMLValidityAuditor
from .mobile import MobileAuditor
from .content_quality import ContentQualityAuditor

ALL_AUDITORS = [
    BrokenLinksAuditor,
    SEOAuditor,
    PerformanceAuditor,
    AccessibilityAuditor,
    SecurityAuditor,
    HTMLValidityAuditor,
    MobileAuditor,
    ContentQualityAuditor,
]
