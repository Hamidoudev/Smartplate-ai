from dataclasses import dataclass, field


@dataclass
class Line:
    text: str
    confidence: float  # 0..1


@dataclass
class TextResult:
    lines: list[Line]
    source: str  # "pdf-text" | "ocr" | "none"
    note: str | None = None

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)

    @property
    def avg_confidence(self) -> float:
        if not self.lines:
            return 0.0
        total = sum(len(line.text) or 1 for line in self.lines)
        return sum(line.confidence * (len(line.text) or 1) for line in self.lines) / total


@dataclass
class Field:
    name: str
    value: str
    confidence: float


@dataclass
class DocumentInput:
    id: str
    type: str  # type déclaré par le déposant
    filename: str


@dataclass
class Metadata:
    registration_id: str
    registration_type: str
    vin: str
    brand: str
    model: str
    manufacture_year: int | None
    category: str | None
    owner_name: str
    documents: list[DocumentInput] = field(default_factory=list)


@dataclass
class DocumentAnalysis:
    document_id: str
    declared_type: str
    detected_type: str
    type_score: float
    language: str
    text_length: int
    avg_confidence: float
    readable: bool
    source: str
    fields: list[Field]
    note: str | None = None


@dataclass
class Check:
    code: str
    status: str  # PASS | WARN | FAIL
    message: str
    document_id: str | None = None


@dataclass
class AnalysisResult:
    result: str  # COMPLETE | INCOMPLETE | REVIEW_REQUIRED
    engine_version: str
    processing_ms: int
    documents: list[DocumentAnalysis]
    checks: list[Check]
