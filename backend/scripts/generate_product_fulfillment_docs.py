"""Attach a staff documentation page and fulfillment template to each digital product."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.database import SessionLocal
from app import models
from app.supply.offers import offers_from_product
from app.supply.templates_lib import FAMILIES, family_for_product


def main() -> None:
    db = SessionLocal()
    created_docs = 0
    try:
        products = db.query(models.Product).filter(models.Product.product_type == models.ProductType.DIGITAL).all()
        cache: dict[tuple[int, str], models.FulfillmentTemplate] = {}
        for product in products:
            family = family_for_product(product)
            spec = FAMILIES[family]
            key = (product.business_id, family)
            tpl = cache.get(key)
            if tpl is None:
                tpl = (
                    db.query(models.FulfillmentTemplate)
                    .filter(
                        models.FulfillmentTemplate.business_id == product.business_id,
                        models.FulfillmentTemplate.family == family,
                    )
                    .first()
                )
                if tpl is None:
                    tpl = models.FulfillmentTemplate(
                        business_id=product.business_id,
                        family=family,
                        name=spec["name"],
                        buyer_slip_html=spec["slip"],
                        staff_markdown=spec["staff"],
                    )
                    db.add(tpl)
                    db.flush()
                cache[key] = tpl
            profile = (
                db.query(models.ProductFulfillmentProfile)
                .filter(models.ProductFulfillmentProfile.product_id == product.id)
                .first()
            )
            if profile is None:
                db.add(models.ProductFulfillmentProfile(product_id=product.id, template_id=tpl.id))
            links = offers_from_product(product)
            link_lines = "\n".join(
                f"- {o.store}: {o.url}" + (f" ({o.price_rub} RUB)" if o.price_rub is not None else "")
                for o in links[:12]
            ) or "- No supply links synced yet. Run sync_supply_offers_from_catalog.py after crossref."
            html = (
                f"<h2>How to purchase</h2><p>{spec['staff'].split('## Activation')[0]}</p>"
                f"<h3>Links (cheapest first)</h3><ul>"
                + "".join(f"<li><a href=\"{o.url}\" target=\"_blank\" rel=\"noreferrer\">{o.store}</a></li>" for o in links[:12])
                + "</ul>"
                f"<h2>How to activate</h2><p>{spec['slip']}</p>"
                f"<pre>{link_lines}</pre>"
            )
            if product.documentation_id:
                doc = db.query(models.Documentation).filter(models.Documentation.id == product.documentation_id).first()
            else:
                doc = None
            if doc is None:
                doc = models.Documentation(
                    business_id=product.business_id,
                    store_id=product.store_id,
                    name=f"Fulfillment: {product.name[:120]}",
                    description="Staff purchase and activation notes",
                    type="text",
                    content=html,
                )
                db.add(doc)
                db.flush()
                product.documentation_id = doc.id
                created_docs += 1
            elif doc.type == "text" and (doc.name or "").startswith("Fulfillment:"):
                doc.content = html
            if product.fulfillment_mode == "inventory" and links:
                product.fulfillment_mode = "supply_auto"
        db.commit()
    finally:
        db.close()
    print(f"documentation rows created: {created_docs}")


if __name__ == "__main__":
    main()
