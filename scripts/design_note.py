"""Build design-note.pdf: uv run --with reportlab python -m scripts.design_note design-note.pdf

Import footer, build, label from scripts.design_note.

Class:
    None.

Method:
    footer(canvas, document) (None): Process footer.
    build(path, pages) (None): Build design note.
    label(name, text) (tuple): Return label.
    code(command, text) (tuple): Return code.

Var:
    INK (Color): Named value for ink.
    GREEN (Color): Named value for green.
    TITLE (str): Named value for title.
    title (ParagraphStyle): Title.
    subtitle (ParagraphStyle): Subtitle.
    heading (ParagraphStyle): Heading.
    body (ParagraphStyle): Payload supplied by the caller.
    PAGES (list): Named value for pages.

Example:
    With the optional reportlab dependency installed

    >>> from scripts.design_note import footer
    >>> from inspect import signature
    >>> 'canvas' in signature(footer).parameters
    True
"""
import sys

from reportlab.lib.colors import Color
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate

INK = Color(.090196, .137255, .2)
GREEN = Color(.105882, .368627, .337255)
TITLE = "Verified warehouse releases"

title = ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=25, leading=29, textColor=INK, spaceAfter=16)
subtitle = ParagraphStyle("subtitle", fontName="Helvetica-Bold", fontSize=11, leading=15.5, textColor=INK,
                          spaceAfter=8)
heading = ParagraphStyle("heading", fontName="Helvetica-Bold", fontSize=13, leading=17, textColor=GREEN,
                         spaceBefore=10, spaceAfter=5)
body = ParagraphStyle("body", fontName="Helvetica", fontSize=11, leading=15.5, textColor=INK, spaceAfter=8)


def footer(canvas, document):
    """Process footer.

    Args:
        canvas (Any): Canvas.
        document (Any): Document.

    Returns:
        None.

    Raises:
        None.
    """
    canvas.setStrokeColor(GREEN)
    canvas.line(54, 46, 558, 46)
    canvas.setFont("Helvetica", 9)
    canvas.setFillColor(INK)
    canvas.drawString(54, 30, TITLE)
    canvas.drawRightString(558, 30, str(document.page))


def build(path, pages):
    """Build design note.

    Args:
        path (str | Path): Location of the target resource.
        pages (Any): Pages.

    Returns:
        None.

    Raises:
        None.
    """
    story = []
    for number, page in enumerate(pages):
        if number:
            story.append(PageBreak())
        for style, text in page:
            story.append(Paragraph(text, style))
    SimpleDocTemplate(path, pagesize=letter, leftMargin=54, rightMargin=54, topMargin=54, bottomMargin=54,
                      title=TITLE).build(story, onFirstPage=footer, onLaterPages=footer)


def label(name, text):
    """Return label.

    Args:
        name (Any): Name that identifies the requested item.
        text (str): Text.

    Returns:
        tuple: Label result.

    Raises:
        None.
    """
    return body, f'<font name="Helvetica-Bold">{name}</font> {text}'


def code(command, text):
    """Return code.

    Args:
        command (Any): Command.
        text (str): Text.

    Returns:
        tuple: Code result.

    Raises:
        None.
    """
    return body, f'<font name="Courier">{command}</font> {text}'


PAGES = [
    [
        (title, TITLE),
        (subtitle, "AlphaSygnal architecture take-home"),
        (heading, "Guarantee"),
        (body, "Every supported reader session pins one complete release. Each product in that release has passed "
               "its contract against the same fixed TPC-H source snapshot. Every declared input artifact matches the "
               "version selected by the manifest. A failed attempt leaves the previous release available."),
        (heading, "Assumptions"),
        label("Freshness.", "A previously verified release remains readable while newer work runs or fails."),
        label("Source.", "A database contains one fixed, locally generated TPC-H snapshot for its lifetime."),
        label("Access.", "The guarantee covers the reader interface, in process or over HTTP. One trusted process "
                         "holds the database file for as long as it runs."),
        label("Authority.", "Product owners define metrics and tests. The release coordinator controls visibility."),
        (heading, "Products and ownership"),
        label("Shared models.", "Line Financials contains one row per order line with exact decimal net revenue, "
                                "shipping fields, and an on-time flag."),
        label("Sales.", "Daily Region Sales aggregates order lines by order date and the customer's region."),
        label("Fulfillment.", "Daily Ship Mode Performance aggregates shipments by ship date and mode. A line "
                              "counts as on time if receipt occurs on or before the committed date."),
        label("Reporting.", "Monthly Commercial Summary rolls each upstream product to month before joining. "
                            "Booked revenue uses order month, and shipping counts use ship month."),
    ],
    [
        (title, "Build, verify, publish"),
        (heading, "Concurrent squads"),
        (body, "The scheduler validates the dependency graph and dispatches ready products by level. Sales and "
               "Fulfillment execute in separate transactions on separate DuckDB connections in one process. A "
               "requested refresh also rebuilds its affected descendants. Every build receives the exact table IDs of "
               "its inputs."),
        (heading, "Evidence and lineage"),
        (body, "Each worker creates a uniquely named table and checks its schema and grain. It compares full "
               "results in both directions with an independently written raw-source reference query, preserving row "
               "multiplicity. This catches omissions and incorrect metric values even when schema and row count "
               "match. The artifact and its verification record commit together. The record includes the source ID, "
               "a digest of the product's definition, input IDs, and check results, so an edited product never "
               "reuses old evidence."),
        (heading, "Atomic publication"),
        (body, "The coordinator serializes publication. Inside one transaction it compares the candidate's base "
               "release ID with the active ID, confirms the manifest covers all products, and checks every artifact's "
               "source, contract, verification record, and input IDs. It inserts the new manifest and moves the active "
               "pointer in the same commit."),
        (heading, "Why readers get a coherent version"),
        (body, "A reader gets the active ID and its manifest in one query. The reader then holds that mapping for its "
               "session. Product tables are immutable under the supported workflow and stay for as long as a reader "
               "holds their release. A reader therefore resolves every product in its session against the same "
               "release even while another release is committed."),
        (heading, "Recovery and retention"),
        (body, "A failed check rolls back that product and prevents the build from reaching publication. Completed "
               "siblings can remain staged without becoming visible. A retry starts from the current active manifest. "
               "Two HTTP requests with disjoint targets may build together. Both can change Reporting, so a stale "
               "publisher gets 409 and must retry. Between batches, pruning retains active and reader-pinned tables. "
               "If a commit or rollback fails, the process exits without closing DuckDB to avoid serving uncommitted "
               "data. Restart recovers the last complete release."),
    ],
    [
        (title, "Race and review"),
        (heading, "Deterministic stale-dependency race"),
        (body, "Sales verifies a refresh using the shared artifact from release A and pauses before publication. The "
               "shared squad refreshes its product, triggering rebuilds of the consumers, and publishes release B. "
               "The original Sales candidate attempts to publish on base A and is rejected. Sales and Reporting "
               "rebuild from release B and commit release C. A reader pinned to A remains on A throughout."),
        (heading, "Run and inspect"),
        code("uv run --locked python -m scripts.demo", "runs SF1 and prints starts, verification, release IDs, stale "
             "rejection, and recovery. Compare the Sales and Fulfillment timestamps to see overlap."),
        code("uv run --locked python -m unittest -v", "covers concurrent transactions, stale publication "
             "and recovery, mismatched lineage with a current base, pinned reads, wrong revenue with unchanged "
             "row count, an interrupted build, abrupt process exit around publication, missing verification "
             "evidence, edited product definitions, pruning, and failed commits. It also runs the demo and the HTTP "
             "server as programs."),
        (heading, "If products must release independently"),
        (body, "Introduce versioned producer compatibility contracts and retain multiple producer artifacts. Allow "
               "consumers to publish independently when their pinned inputs satisfy those contracts. Keep an explicit "
               "composition manifest for readers that query across products. A compatibility change then forces a "
               "consumer rebuild or keeps the consumer on an older producer version."),
        (heading, "Operating limits"),
        (body, "The fixed snapshot avoids mutable-ingest races. A live source would need snapshot IDs backed by "
               "immutable data or transactional time travel. The single-process coordinator fits local DuckDB. "
               "Distributed publishers would need a shared transactional catalog and a fenced compare-and-swap "
               "on the active release. Full reconciliation trades compute for a simple local correctness argument. An "
               "SF1 build needs about 4 GB of memory. Rollback to an earlier release is out of scope, because a fixed "
               "snapshot lets any release be rebuilt. Whatever runs the coordinator for long must restart it after "
               "an abnormal exit."),
    ],
]

if __name__ == "__main__":
    build(sys.argv[1], PAGES)
