from dataclasses import dataclass

from editor.chapters import read_chapter_draft
from release.catalog import read_edition, store_edition
from release.manifest import chapter_order
from release.package import build_edition_package
from release.receipts import PublishReceipt, lookup_publish_receipt, record_publish_receipt
from service import atomic, fields, identifier, require


@dataclass(frozen=True)
class FrozenEdition:
    receipt: PublishReceipt
    package: dict

    def to_dict(self):
        return {'edition': self.receipt.edition, 'receipt': self.receipt.to_dict(), 'package': self.package}


def publish_edition(db, data):
    fields(data, 'request', 'draft', 'order')
    request = identifier(data['request'])
    draft_name = identifier(data['draft'])
    order = chapter_order(data['order'])
    parameters = {'draft': draft_name, 'order': list(order)}
    with atomic(db):
        receipt = lookup_publish_receipt(db, request, parameters)
        if receipt is not None:
            return FrozenEdition(receipt, read_edition(db, receipt.edition))
        draft = read_chapter_draft(db, draft_name)
        require(set(order) == set(draft.order), 'publish_chapter_mismatch')
        package = build_edition_package(request, order, draft.chapters)
        receipt = PublishReceipt(request, package.manifest.edition)
        store_edition(db, package)
        record_publish_receipt(db, receipt, parameters)
        return FrozenEdition(receipt, package.to_dict())
