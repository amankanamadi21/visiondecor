#!/usr/bin/env python3
"""
Seed the furniture_catalog table with real, purchasable products.

2026-09-09: replaced the original mock catalog with 30 real products,
manually researched (not scraped, not fabricated) from real Indian
retailers — IKEA India, Urban Ladder, Pepperfry, Home Centre, Wakefit,
Obeetee, Homesake — each with a real name, real current price, real
dimensions from the retailer's own spec sheet, and a real link to the
actual product page. `price_verified_at` records exactly when each was
checked, so a stale price reads as stale, not as live (see PLAN.md for the
full research methodology and the honest caveats noted per item below).

2026-09-18: `image_url` now hotlinks each product's real retailer photo
too (previously a deliberate picsum.photos placeholder — the user asked
for real thumbnails, understanding and accepting the hotlinking trade-off
this reverses; see PLAN.md for that decision). Every one of the 30 URLs
below was found and verified live — fetched directly or, where a
retailer's CDN blocks scripted requests with a bot-detection 403 (some
Pepperfry `ii1.pepperfry.com` images), verified through a real-content
proxy fetch instead — never guessed or pattern-matched from a product
name. `image_url` was never the load-bearing fact in this catalog (the
real name/price/`product_url` link is, and still is); if a hotlinked image
ever breaks (a retailer reorganizes its CDN), the "View real product ↗"
link keeps pointing at the genuine item regardless.

Several items are the closest real, currently-in-stock match rather than an
exact match to the original mock description — flagged inline below with
NOTE comments, never silently substituted. A few thin/flat items (rugs,
curtains, a pendant lampshade) had one dimension not stated by the retailer;
those are flagged ESTIMATED inline and are the only non-retailer-sourced
numbers in this file.

Usage:
    source .venv/bin/activate
    python scripts/seed_catalog.py            # adds every row whose product_url isn't in the DB yet
    python scripts/seed_catalog.py --reset     # wipes and reseeds the catalog

2026-11-12: the catalog grew from 30 to more products (CATALOG_ADDITIONS
below, same research rules: real, currently-listed products, every value
read from a live retailer page). Seeding is now additive by product_url, so
an existing database gains the new rows without --reset, which would orphan
designs that reference today's rows.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.config import get_config
from backend.db import init_engine
from backend.models import FurnitureCatalogItem
from sqlalchemy.orm import Session

VERIFIED = date(2026, 9, 9)  # the date every row below was actually checked live

# name, category, style_tags, color, price(INR), currency, W_cm, D_cm, H_cm, image_url, product_url
CATALOG_SEED = [
    # --- Sofas (real, IKEA India / Pepperfry / Urban Ladder) ---
    ("ÄPPLARYD 3-Seat Sofa", "sofa", ["Scandinavian", "Minimalist"], "Lejde light grey", 78990, "INR", 231, 93, 82,
     "https://www.ikea.com/in/en/images/products/aepplaryd-3-seat-sofa-lejde-light-grey__0992909_pe820327_s5.jpg", "https://www.ikea.com/in/en/p/aepplaryd-3-seat-sofa-lejde-light-grey-30506244/"),
    ("Chesterfield Leather Three Seater Sofa", "sofa", ["Traditional"], "Brown", 329000, "INR", 208, 86, 76,
     "https://ii1.pepperfry.com/media/catalog/product/c/h/1600x1760/chesterfield-leather-three-seater-sofa-in-brown-color-chesterfield-leather-three-seater-sofa-in-brow-8j4pks.jpg", "https://www.pepperfry.com/product/chesterfield-leather-three-seater-sofa-in-brown-colour-2265127.html"),
    ("Chelsea Right Aligned 3 Seater Sectional Sofa", "sofa", ["Modern", "Contemporary"], "Vapour Grey", 64999, "INR", 271, 158, 75,
     "https://cdn.swadeshonline.com/v2/patient-paper-41f385/swad-p/wrkr/products/pictures/item/free/original/dof_FDylT7-b.jpg", "https://www.urbanladder.com/product/chelsea-right-sectional-sofa-vapour-grey-7520574"),
    # --- Chairs ---
    ("Owen Fabric Lounge Chair", "chair", ["Modern", "Contemporary"], "Matte mustard yellow", 9999, "INR", 55.9, 54.4, 82.3,
     "https://cdn.swadeshonline.com/v2/patient-paper-41f385/swad-p/wrkr/products/pictures/item/free/original/h7KrEJXjD-Owen-Fabric-Lounge-Chair-in-Matte-Mustard-Yellow-Colour.jpeg", "https://www.urbanladder.com/product/owen-lounge-chair-in-matte-mustard-yellow-colour-8148082"),
    ("RÖNNINGE Chair", "chair", ["Scandinavian", "Minimalist"], "Birch", 8950, "INR", 46, 49, 79,
     "https://www.ikea.com/in/en/images/products/roenninge-chair-birch__0642047_pe700849_s5.jpg", "https://www.ikea.com/in/en/p/roenninge-chair-birch-80400754/"),
    ("Raglan Metal Bar Stool", "chair", ["Industrial"], "Black", 5749, "INR", 40.64, 40.64, 106.68,
     "https://ii1.pepperfry.com/media/catalog/product/r/a/1600x1760/raglan-metal-bar-stool-in-black-colour-raglan-metal-bar-stool-in-black-colour-ukfhk6.jpg", "https://www.pepperfry.com/product/raglan-metal-low-back-bar-stool-in-black-colour-1932943.html"),
    ("Genoa Fabric Wing Chair", "chair", ["Traditional"], "Cobalt", 19999, "INR", 95, 69, 107,
     "https://cdn.swadeshonline.com/v2/patient-paper-41f385/swad-p/wrkr/products/pictures/item/free/original/OvirlKJ6Yp-1.jpg", "https://www.urbanladder.com/product/genoa-wing-chair-in-cobalt-colour-8148077"),
    ("Green Soul Jupiter Superb Ergonomic Mesh Office Chair", "chair", ["Modern"], "Black", 8989, "INR", 65, 50, 115,
     "https://m.media-amazon.com/images/I/818ZGrvpepL._SL1500_.jpg", "https://www.amazon.in/Green-Jupiter-Superb-Multi-Tilt-2-Dimensional-Adjustable/dp/B0987V3K22"),
    # --- Beds ---
    # NOTE: engineered wood/particleboard wood-effect finish, not solid natural timber.
    ("NODELAND Bed Frame", "bed", ["Minimalist", "Scandinavian"], "Medium brown", 10990, "INR", 165.3, 204.6, 68.0,
     "https://www.ikea.com/in/en/images/products/nodeland-bed-frame-medium-brown__0752420_pe747436_s5.jpg", "https://www.ikea.com/in/en/p/nodeland-bed-frame-medium-brown-s29308527/"),
    ("Lewis Fabric Queen Size Bed", "bed", ["Contemporary", "Modern"], "Cloud beige / walnut brown", 49610, "INR", 160, 213, 108,
     "https://cdn.swadeshonline.com/v2/patient-paper-41f385/swad-p/wrkr/products/pictures/item/free/original/_PEGLnpTHC-1.jpg", "https://www.urbanladder.com/product/lewis-upholstered-queen-size-non-storage-bed-in-cloud-beige-and-walnut-brown-9821427"),
    ("Morris Metal Queen Size Bed", "bed", ["Industrial"], "Black", 11528, "INR", 160, 193, 91,
     "https://cdn.swadeshonline.com/v2/patient-paper-41f385/swad-p/wrkr/products/pictures/item/free/original/Afxa2I833B-00Baseimage-(1).jpg", "https://www.urbanladder.com/product/morris-metal-queen-size-non-storage-bed-in-black-finish-7524322"),
    # --- Tables ---
    # NOTE: matte-black steel frame, not chrome.
    ("KLINGSBO Coffee Table", "table", ["Modern", "Contemporary"], "Black / clear glass", 6990, "INR", 116, 78, 49,
     "https://www.ikea.com/in/en/images/products/klingsbo-coffee-table-black-clear-glass__80789_pe205172_s5.jpg", "https://www.ikea.com/in/en/p/klingsbo-coffee-table-black-clear-glass-40161557/"),
    # NOTE: solid mango wood in a walnut finish, described by the retailer as "contemporary" —
    # closest in-stock real match for an industrial/reclaimed-look coffee table; true
    # industrial/reclaimed options found were out of stock at verification time.
    ("Quinn Rectangular Solid Wood Coffee Table", "table", ["Traditional"], "Danish walnut", 14999, "INR", 120, 59.95, 42.42,
     "https://cdn.swadeshonline.com/v2/patient-paper-41f385/swad-p/wrkr/products/pictures/item/free/original/MuwzbgZJRh-1.jpg", "https://www.urbanladder.com/product/quinn-rectangular-solid-wood-coffee-table-in-danish-walnut-finish-8340209"),
    ("BORGEBY Side Table", "table", ["Scandinavian", "Minimalist"], "Birch veneer", 7990, "INR", 46, 46, 55,
     "https://www.ikea.com/in/en/images/products/borgeby-side-table-birch-veneer__1472146_pe997462_s5.jpg", "https://www.ikea.com/in/en/p/borgeby-side-table-birch-veneer-60619881/"),
    # NOTE: has 2 shelves + a pull-out keyboard tray, not a literal drawer — no
    # drawer-equipped walnut/black-steel desk was found in stock.
    ("Wakefit Elarox Multi Purpose Study Table", "table", ["Minimalist", "Industrial"], "Columbian walnut / matt black", 8877, "INR", 114.8, 55.8, 85.8,
     "https://ik.imagekit.io/2xkwa8s1i/img/npl_raw_images/WST/WSTELAROXCW/WSTELAROXCW-1.jpg?tr=w-3840", "https://www.wakefit.co/study-tables/elarox-multi-purpose-study-table/WSTELAROXCW"),
    # --- Cabinets ---
    ("Rhodes 3 Door Solid Wood Sideboard", "cabinet", ["Modern", "Contemporary"], "Amber walnut", 22999, "INR", 130.048, 39.6, 74.93,
     "https://cdn.swadeshonline.com/v2/patient-paper-41f385/swad-p/wrkr/products/pictures/item/free/original/_vbA3VfXRVB-1.jpg", "https://www.urbanladder.com/product/rhodes-3-door-solid-wood-sideboard-in-amber-walnut-finish-7520279"),
    # NOTE: solid wood with woven rattan-mesh door fronts, not pure natural rattan —
    # true natural-rattan cabinets found were out of stock.
    ("Canvera 2-Door Sideboard with Rattan Mesh Front", "cabinet", ["Scandinavian", "Traditional"], "Walnut", 45499, "INR", 99, 43, 84,
     "https://ii1.pepperfry.com/media/catalog/product/c/a/1600x1760/canvera-2-door-sideboard-with-rattan-mesh-front-in-wa-canvera-2-door-sideboard-with-rattan-mesh-fron-s5djdj.jpg", "https://www.pepperfry.com/product/canvera-2-door-sideboard-with-rattan-mesh-front-in-wa-2286823.html"),
    ("BESTÅ TV Bench", "cabinet", ["Modern", "Minimalist"], "Black-brown", 9200, "INR", 120, 40, 48,
     "https://www.ikea.com/in/en/images/products/besta-tv-bench-black-brown__0341771_pe531784_s5.jpg", "https://www.ikea.com/in/en/p/besta-tv-bench-black-brown-s39219408/"),
    # --- Shelves ---
    # NOTE: a single shelf, not a multi-piece set.
    ("LACK Wall Shelf", "shelf", ["Minimalist", "Scandinavian"], "White", 1690, "INR", 110, 26, 5,
     "https://www.ikea.com/in/en/images/products/lack-wall-shelf-white__0641087_pe700250_s5.jpg", "https://www.ikea.com/in/en/p/lack-wall-shelf-white-70282181/"),
    # NOTE: metal only (no pipe+wood combo) and grey rather than black — closest
    # in-stock industrial-style bookshelf found; a taller (~180cm) black
    # pipe-and-wood bookshelf could not be confirmed in current stock.
    ("Westin Metal Book Shelf", "shelf", ["Industrial", "Modern"], "Grey", 6599, "INR", 50, 32.5, 149,
     "https://ii1.pepperfry.com/media/catalog/product/w/e/1600x1760/westin-book-shelf-in-grey-colour-by-trevi-furniture-westin-book-shelf-in-grey-colour-by-trevi-furnit-tdwpwd.jpg", "https://www.pepperfry.com/product/westin-metal-book-shelf-in-grey-finish-1886561.html"),
    # --- Lighting ---
    # NOTE: a straight candlestick-style lamp, not arc-shaped — real arc floor
    # lamps found were only available in black, not gold; chosen for its
    # correct base size and color.
    ("HOMESAKE Contemporary Decor Floor Lamp", "lighting", ["Contemporary", "Modern"], "Gold", 4398, "INR", 33, 33, 142,
     "https://media-uk.landmarkshops.in/cdn-cgi/image/h=750,w=750,q=85,fit=cover/homecentre/1000011154516-1000011154515_01-2100.jpg", "https://www.homecentre.in/in/en/Decor/Lighting/Floor-Lamps/HOMECENTRE-HOMESAKE-Contemporary-Decor-Gold-Metal-Floor-Lamp/p/1000011154516"),
    # ESTIMATED height: IKEA lists only a 45cm diameter for this lampshade, no
    # separate height — approximated as equal to diameter (a paper lantern
    # shade is roughly spherical); every other figure here is retailer-stated.
    ("GULLSUDARE Pendant Lamp Shade", "lighting", ["Scandinavian", "Minimalist"], "White", 399, "INR", 45, 45, 45,
     "https://www.ikea.com/in/en/images/products/gullsudare-pendant-lamp-shade-white-handmade__1385301_pe963263_s5.jpg", "https://www.ikea.com/in/en/p/gullsudare-pendant-lamp-shade-white-handmade-70603870/"),
    ("Industrial Metal Hanging Pendant Light", "lighting", ["Industrial"], "Black", 1299, "INR", 18.5, 18.5, 28,
     "https://www.homesake.in/cdn/shop/files/IH0B196_theme.jpg?v=1747737285&width=1946", "https://www.homesake.in/products/industrial-metal-hanging-pendant-light-wire-mesh-metal-cage-black"),
    # --- Rugs ---
    ("Chevron Carpet", "rug", ["Scandinavian", "Minimalist"], "White / beige", 10300, "INR", 154.94, 220.98, 1,
     "https://cdn.swadeshonline.com/v2/patient-paper-41f385/swad-p/wrkr/products/pictures/item/free/original/3OEnTu0K7X-0.jpg", "https://www.urbanladder.com/product/chevron-carpet-5-x-7-9657301"),
    # ESTIMATED height: retailer didn't state pile height for this item —
    # 1cm used to match the other real rug above (a standard pile thickness).
    ("Empress Hand Knotted Woollen Rug", "rug", ["Traditional"], "Deep red / burgundy with gold medallion", 69300, "INR", 152.4, 243.84, 1,
     "https://www.obeetee.in/cdn/shop/files/0300080541.jpg?v=1756801518&width=1500", "https://www.obeetee.in/products/empress-hand-knotted-woollen-and-cotton-rug"),
    # --- Curtains ---
    # ESTIMATED depth: fabric thickness not stated by the retailer for either
    # curtain below — 1cm used (standard fabric-panel convention already used
    # elsewhere in this catalog for thin/flat items).
    ("DYTÅG Curtains (1 Pair)", "curtain", ["Contemporary", "Minimalist"], "White", 6490, "INR", 145, 250, 1,
     "https://www.ikea.com/in/en/images/products/dytag-curtains-1-pair-white-with-heading-tape__0803894_pe769366_s5.jpg", "https://www.ikea.com/in/en/p/dytag-curtains-1-pair-with-heading-tape-white-60466717/"),
    # NOTE: 100% polyester (mostly recycled), not velvet — no fetchable green
    # velvet blackout curtain was found in stock.
    ("MAJGULL Block-Out Curtains (1 Pair)", "curtain", ["Traditional", "Industrial"], "Dark green", 3990, "INR", 145, 250, 1,
     "https://www.ikea.com/in/en/images/products/majgull-block-out-curtains-1-pair-dark-green-with-heading-tape__1279699_pe931575_s5.jpg", "https://www.ikea.com/in/en/p/majgull-block-out-curtains-1-pair-dark-green-with-heading-tape-30586028/"),
    # --- Decor ---
    # NOTE: pot material is listed as plastic, not confirmed ceramic.
    ("3Ft Artificial Variegated Dracaena Plant with Pot", "decor", ["Contemporary", "Scandinavian"], "Green", 3399, "INR", 48.1, 38.9, 85,
     "https://ii1.pepperfry.com/media/catalog/product/3/f/1600x1760/3ft--variegated-dracaena-in-pot-polyster-artifical-plant-3ft--variegated-dracaena-in-pot-polyster-ar-9eykvi.jpg", "https://www.pepperfry.com/product/3ft-artificial-variegated-dracaena-plant-with-pot-2313289.html"),
    ("Multicolor Canvas Framed Abstract Wall Art", "decor", ["Modern", "Contemporary"], "Multicolour", 2189, "INR", 58.42, 5.08, 88.9,
     "https://ii1.pepperfry.com/media/catalog/product/b/e/1600x1760/beautiful-stretched-canvas-abstract-blue-and-multicolor-painting-digital-print-beautiful-stretched-c-eth2fj.jpg", "https://www.pepperfry.com/product/1pc-multicolor-canvas-framed-abstract-wall-art-2271565.html"),
    ("Handmade Macrame Wall Hanging with Pine Wood Shelf", "decor", ["Scandinavian", "Traditional"], "Off white", 432, "INR", 30.48, 15.24, 67.056,
     "https://ii1.pepperfry.com/media/catalog/product/h/a/1600x1760/handmade-macrame-wall-hanging-with-pine-wood-shelf-in-off-white-by-ecofynd-handmade-macrame-wall-han-qucacy.jpg", "https://www.pepperfry.com/product/handmade-macrame-wall-hanging-with-pine-wood-shelf-in-off-white-by-ecofynd-2104684.html"),
]


VERIFIED_2026_11 = date(2026, 11, 12)

# 2026-11-12 additions — same tuple format and research rules as CATALOG_SEED:
# 38 real products (IKEA India, Urban Ladder, Homesake, Obeetee, Life n Colors),
# each product page re-fetched and its price matched on 2026-11-12, and each
# image URL confirmed to load. Urban Ladder prices are its current sale price.
CATALOG_ADDITIONS = [
    # --- Sofas ---
    ("KLIPPAN 2-seat sofa", "sofa", ["Minimalist", "Scandinavian"], "Vissle green", 24990, "INR", 180, 88, 66, "https://www.ikea.com/in/en/images/products/klippan-2-seat-sofa-vissle-green__1577876_pe1033622_s5.jpg", "https://www.ikea.com/in/en/p/klippan-2-seat-sofa-vissle-green-s59561664/"),
    ("Nolan 3 Seater Leatherette Sofa (Tan)", "sofa", ["Industrial", "Modern"], "Tan", 34999, "INR", 216, 87, 90, "https://cdn.swadeshonline.com/v2/patient-paper-41f385/swad-p/wrkr/products/pictures/item/free/original/Lzs1uG_2-Yu-b.png", "https://www.urbanladder.com/product/nolan-sofa-tan-leatherette-7520572"),
    ("Vetra 3 Seater Leather Sofa In Olive Colour", "sofa", ["Modern", "Minimalist"], "Olive", 94999, "INR", 232, 94, 88, "https://cdn.swadeshonline.com/v2/patient-paper-41f385/swad-p/wrkr/products/pictures/item/free/original/uCtAB2Irm4-a.jpg", "https://www.urbanladder.com/product/vetra-3-seater-leather-sofa-in-olive-9227440"),
    ("Scandinavian Mira Three Seater Sofa Beige Matte Finish", "sofa", ["Scandinavian", "Minimalist"], "Beige", 163875, "INR", 226, 86, 78, "https://cdn.swadeshonline.com/v2/patient-paper-41f385/swad-p/wrkr/products/pictures/item/free/original/ny9smjPKTH-1.jpg", "https://www.urbanladder.com/product/scandinavian-mira-three-seater-sofa-beige-matte-finish-10241433"),
    ("Leeroy 3 Seater Leather Recliner Sofa in Oyster White", "sofa", ["Modern", "Contemporary"], "Oyster White", 219999, "INR", 264, 95, 102, "https://cdn.swadeshonline.com/v2/patient-paper-41f385/swad-p/wrkr/products/pictures/item/free/original/VE1NsOrGuvg-1.jpg", "https://www.urbanladder.com/product/leeroy-3-seater-leather-recliner-sofa-in-oyster-white-8144333"),
    # --- Beds ---
    ("GRIMSBU Bed Frame", "bed", ["Industrial", "Minimalist"], "Grey", 5990, "INR", 142, 202, 55, "https://www.ikea.com/in/en/images/products/grimsbu-bed-frame-grey__0749249_pe747240_s5.jpg", "https://www.ikea.com/in/en/p/grimsbu-bed-frame-grey-60458755/"),
    # NOTE: retailer title says "Upholstered" but its spec table says "Without Upholstery"; title kept verbatim.
    ("Dynasty Solid Wood King Size Upholstered Bed Without Storage (Provincial Teak Finish)", "bed", ["Traditional"], "Provincial Teak", 34492, "INR", 188, 206, 163, "https://cdn.swadeshonline.com/v2/patient-paper-41f385/swad-p/wrkr/products/pictures/item/free/original/PwwQ--91--a.png", "https://www.urbanladder.com/product/dynasty-solid-wood-non-storage-king-bed-in-provincial-teak-finish-9253610"),
    # NOTE: IKEA lists no overall height; 120 cm is its stated headboard height (the tallest point).
    ("IDANÄS Upholstered Ottoman Bed", "bed", ["Scandinavian", "Modern"], "Naggen beige", 55990, "INR", 190, 224, 120, "https://www.ikea.com/in/en/images/products/idanaes-upholstered-ottoman-bed-naggen-beige__1322777_pe942237_s5.jpg", "https://www.ikea.com/in/en/p/idanaes-upholstered-ottoman-bed-naggen-beige-30588089/"),
    ("Fiji Wingback Cane and Solid Wood Queen Size Hydraulic-Storage Bed in Nappa Tan Leatherette", "bed", ["Traditional", "Contemporary"], "Nappa Tan", 84999, "INR", 165, 209, 120, "https://cdn.swadeshonline.com/v2/patient-paper-41f385/swad-p/wrkr/products/pictures/item/free/original/RoabzeDE4K-a.jpg", "https://www.urbanladder.com/product/fiji-wingback-cane-and-solid-wood-queen-size-hydraulic-storage-bed-in-nappa-tan-leatherette-10358611"),
    # --- Chairs ---
    ("GÄVLE Easy Chair", "chair", ["Scandinavian", "Minimalist"], "Diseröd red", 2990, "INR", 54, 68, 70, "https://www.ikea.com/in/en/images/products/gaevle-easy-chair-diseroed-red__1323639_pe942787_s5.jpg", "https://www.ikea.com/in/en/p/gaevle-easy-chair-diseroed-red-10588844/"),
    ("POÄNG Armchair", "chair", ["Scandinavian", "Modern"], "Birch veneer / Vissle deep green", 13990, "INR", 68, 82, 100, "https://www.ikea.com/in/en/images/products/poaeng-armchair-birch-veneer-vissle-deep-green__1507263_pe1009205_s5.jpg", "https://www.ikea.com/in/en/p/poaeng-armchair-birch-veneer-vissle-deep-green-s19625328/"),
    ("Scandinavian Lucian Lounge Chair Green Black Finish", "chair", ["Scandinavian", "Minimalist"], "Green", 38095, "INR", 74, 73, 83, "https://cdn.swadeshonline.com/v2/patient-paper-41f385/swad-p/wrkr/products/pictures/item/free/original/c7C6haIOCS-1.jpg", "https://www.urbanladder.com/product/scandinavian-lucian-lounge-chair-green-black-finish-10241408"),
    # --- Tables ---
    ("LACK Side Table", "table", ["Minimalist", "Scandinavian"], "White", 999, "INR", 35, 35, 35, "https://www.ikea.com/in/en/images/products/lack-side-table-white__1057250_pe848800_s5.jpg", "https://www.ikea.com/in/en/p/lack-side-table-white-10514792/"),
    ("Dyson Abstract Metal Coffee Table", "table", ["Industrial", "Modern"], "Brown (Teak finish)", 6999, "INR", 75, 75, 40, "https://cdn.swadeshonline.com/v2/patient-paper-41f385/swad-p/wrkr/products/pictures/item/free/original/C-J8dKsnLj-1.jpg", "https://www.urbanladder.com/product/dyson-abstract-metal-coffee-table-in-teak-finish-7518967-9420695"),
    ("STOCKHOLM 2025 Coffee Table", "table", ["Scandinavian", "Contemporary"], "Oak veneer / Glass", 19990, "INR", 97, 97, 38, "https://www.ikea.com/in/en/images/products/stockholm-2025-coffee-table-oak-veneer-glass__1362696_pe955296_s5.jpg", "https://www.ikea.com/in/en/p/stockholm-2025-coffee-table-oak-veneer-glass-00586553/"),
    ("MÖRBYLÅNGA Dining Table", "table", ["Scandinavian", "Modern"], "Oak veneer brown stained", 49990, "INR", 140, 85, 75, "https://www.ikea.com/in/en/images/products/moerbylanga-table-oak-veneer-brown-stained__0737108_pe740890_s5.jpg", "https://www.ikea.com/in/en/p/moerbylanga-table-oak-veneer-brown-stained-70386249/"),
    # --- Cabinets ---
    ("BAGGEBO TV Bench", "cabinet", ["Industrial", "Minimalist"], "Metal / White", 1790, "INR", 90, 35, 40, "https://www.ikea.com/in/en/images/products/baggebo-tv-bench-metal-white__1023961_pe833372_s5.jpg", "https://www.ikea.com/in/en/p/baggebo-tv-bench-metal-white-50483878/"),
    ("FABRIKÖR Glass-Door Cabinet", "cabinet", ["Industrial", "Contemporary"], "Black-blue", 16990, "INR", 81, 42, 113, "https://www.ikea.com/in/en/images/products/fabrikoer-glass-door-cabinet-black-blue__0644200_pe702481_s5.jpg", "https://www.ikea.com/in/en/p/fabrikoer-glass-door-cabinet-black-blue-80363172/"),
    ("Saar Teak Wood Bar Cabinet", "cabinet", ["Traditional"], "Brown (Espresso finish)", 39999, "INR", 95, 45, 110, "https://cdn.swadeshonline.com/v2/patient-paper-41f385/swad-p/wrkr/products/pictures/item/free/original/4us1LkvTy-a.jpg", "https://www.urbanladder.com/product/saar-teak-wood-bar-cabinet-in-expresso-teak-finish-9994090"),
    ("PAX / MEHAMN Wardrobe with Sliding Doors", "cabinet", ["Modern", "Contemporary"], "Dark grey black / Walnut", 95500, "INR", 200, 66, 236.4, "https://www.ikea.com/in/en/images/products/pax-mehamn-wardrobe-with-sliding-doors-dark-grey-black-double-sided-walnut__1486718_pe1002544_s5.jpg", "https://www.ikea.com/in/en/p/pax-mehamn-wardrobe-with-sliding-doors-dark-grey-black-double-sided-walnut-s39630588/"),
    # --- Shelves ---
    ("SVENSHULT Wall Shelf", "shelf", ["Minimalist", "Industrial"], "Grey-green", 999, "INR", 60, 20, 35, "https://www.ikea.com/in/en/images/products/svenshult-wall-shelf-grey-green__1242876_pe920450_s5.jpg", "https://www.ikea.com/in/en/p/svenshult-wall-shelf-grey-green-70557260/"),
    ("Austen Solid Wood Bookshelf", "shelf", ["Traditional"], "Amber Walnut", 9999, "INR", 50.8, 27.94, 180, "https://cdn.swadeshonline.com/v2/patient-paper-41f385/swad-p/wrkr/products/pictures/item/free/original/ca4AAoaMc-Austen-Bookshelf-Display-Unit-45-Book-Capacity-Finish-Amber-Walnut.jpeg", "https://www.urbanladder.com/product/austen-bookshelf-display-unit-45-book-capacity-finish-amber-walnut-8503645"),
    ("BILLY / OXBERG Bookcase Combination with Glass Doors", "shelf", ["Scandinavian", "Traditional"], "Brown walnut effect", 33970, "INR", 160, 30, 202, "https://www.ikea.com/in/en/images/products/billy-oxberg-bookcase-combination-w-glass-doors-brown-walnut-effect__1602204_pe1043296_s5.jpg", "https://www.ikea.com/in/en/p/billy-oxberg-bookcase-combination-w-glass-doors-brown-walnut-effect-s79483769/"),
    ("Malabar Solid Wood Bookshelf", "shelf", ["Contemporary", "Industrial"], "Amber Walnut", 34999, "INR", 89, 45.5, 190, "https://cdn.swadeshonline.com/v2/patient-paper-41f385/swad-p/wrkr/products/pictures/item/free/original/ubcOWmIvP-a.jpg", "https://www.urbanladder.com/product/malabar-bookshelf-display-cabinet-55-book-capacity-amber-walnut-metal-channel-8602675"),
    # --- Lighting ---
    # NOTE: H is IKEA's stated minimum hanging height (no body height listed); a pendant's footprint is what layout uses.
    ("STOCKHOLM 2025 Pendant Lamp, Glass/Brass-plated 54 cm", "lighting", ["Contemporary"], "Clear glass / Brass", 16990, "INR", 54, 54, 50, "https://www.ikea.com/in/en/images/products/stockholm-2025-pendant-lamp-glass-brass-plated__1285162_pe933235_s5.jpg", "https://www.ikea.com/in/en/p/stockholm-2025-pendant-lamp-glass-brass-plated-10585954/"),
    # NOTE: converted from inches (15 x 12.6 in); depth = width because the retailer calls it round.
    ("Modern Black Gold Crystal Chandelier 5 Lights 3-Tier", "lighting", ["Traditional", "Contemporary"], "Black / Gold", 9250, "INR", 38.1, 38.1, 32.0, "https://cdn.shopify.com/s/files/1/0561/8188/3013/files/IH0E358_theme.jpg?v=1747737811", "https://www.homesake.in/products/modern-black-gold-crystal-chandelier-5-lights-15-7-in-ceiling-pendant-light-fixtuers-round-3-tiers-chandelier"),
    ("Royal Carving Antique White Wooden Floor Lamp with Beige Fabric Shade", "lighting", ["Traditional"], "Antique White / Beige", 3399, "INR", 33, 33, 140, "https://cdn.shopify.com/s/files/1/0561/8188/3013/files/61Riaz4gK6L.jpg?v=1778574964", "https://www.homesake.in/products/royal-carving-antique-white-finish-wooden-floor-lamp"),
    ("STRANDAD Table Lamp, Rice Paper Shade", "lighting", ["Scandinavian", "Minimalist"], "White / Black", 799, "INR", 15, 15, 29, "https://www.ikea.com/in/en/images/products/strandad-table-lamp-white-black__1403320_pe969303_s5.jpg", "https://www.ikea.com/in/en/p/strandad-table-lamp-white-black-20594849/"),
    # --- Rugs (length x width x thickness) ---
    # ESTIMATED: 1.5 cm pile thickness (Obeetee states none). Price is the 8 x 5 ft variant in the URL.
    ("Tsetang Hand Knotted Woollen and Viscose Rug (8 x 5 ft)", "rug", ["Contemporary", "Industrial"], "Grey", 92400, "INR", 244, 152, 1.5, "https://cdn.shopify.com/s/files/1/0587/0741/1096/files/1_ed9285ec-54cc-4193-89a6-1ec99c361861.jpg?v=1784530818", "https://www.obeetee.in/products/tsetang-hand-knotted-woollen-and-viscose-rug?variant=48450477523166"),
    # ESTIMATED: 1.5 cm pile thickness. Price is the 8 x 5 ft variant in the URL.
    ("Dhunsar Hand Tufted Woollen Rug (8 x 5 ft)", "rug", ["Contemporary", "Modern"], "Beige", 33600, "INR", 244, 152, 1.5, "https://cdn.shopify.com/s/files/1/0587/0741/1096/files/Layer4_b8a34673-009c-4c09-b80c-f21a43b4ff81.jpg?v=1782376204", "https://www.obeetee.in/products/dhunsar-hand-tufted-woollen-rug?variant=48403293733086"),
    # ESTIMATED: 1 cm thickness (IKEA states none).
    ("VÄNDPLATS Rug, Low Pile, Dotted", "rug", ["Modern", "Scandinavian"], "White / Black dotted", 5290, "INR", 195, 133, 1, "https://www.ikea.com/in/en/images/products/vaendplats-rug-low-pile-white-black-dotted__1370843_pe958911_s5.jpg", "https://www.ikea.com/in/en/p/vaendplats-rug-low-pile-white-black-dotted-40600948/"),
    ("TIPHEDE Rug, Flatwoven Cotton", "rug", ["Modern", "Minimalist"], "Natural / Black", 899, "INR", 180, 120, 0.2, "https://www.ikea.com/in/en/images/products/tiphede-rug-flatwoven-natural-black__0772066_pe755879_s5.jpg", "https://www.ikea.com/in/en/p/tiphede-rug-flatwoven-natural-black-00456759/"),
    # --- Curtains (panel width x 1 cm ESTIMATED fabric depth x length) ---
    # Sold as a single panel; price is the 8 ft (244 cm) variant in the URL.
    ("Areca Sheer Embroidered Curtain (single panel, 8 ft)", "curtain", ["Contemporary", "Traditional"], "Oatmeal with Espresso Brown embroidery", 9600, "INR", 122, 1, 244, "https://cdn.shopify.com/s/files/1/0779/4887/9170/files/areca-curtain-rod-pocket-header-star-stitch-detail.webp?v=1793626031", "https://lifencolors.in/products/areca-readymade-curtain?variant=67993343623490"),
    ("SANELA Cotton Velvet Curtains (1 Pair)", "curtain", ["Modern", "Contemporary"], "Dark Brown", 4490, "INR", 140, 1, 250, "https://www.ikea.com/in/en/images/products/sanela-curtains-1-pair-dark-brown-with-heading-tape__1478265_pe999479_s5.jpg", "https://www.ikea.com/in/en/p/sanela-curtains-1-pair-dark-brown-with-heading-tape-80632103/"),
    ("SILVERLÖNN Sheer Curtains (1 Pair)", "curtain", ["Scandinavian", "Minimalist"], "White", 1490, "INR", 145, 1, 250, "https://www.ikea.com/in/en/images/products/silverloenn-sheer-curtains-1-pair-white-with-heading-tape__0913763_pe783726_s5.jpg", "https://www.ikea.com/in/en/p/silverloenn-sheer-curtains-1-pair-white-with-heading-tape-40491039/"),
    # --- Decor ---
    ("HOVET Full-Length Mirror, Aluminium Frame", "decor", ["Minimalist", "Modern"], "Black", 11990, "INR", 78, 6, 196, "https://www.ikea.com/in/en/images/products/hovet-mirror-black__1100259_pe866096_s5.jpg", "https://www.ikea.com/in/en/p/hovet-mirror-black-50515916/"),
    ("KUTTERSMYCKE Wall Clock 46 cm", "decor", ["Industrial", "Traditional"], "Black / Gold", 3490, "INR", 46, 6.5, 46, "https://www.ikea.com/in/en/images/products/kuttersmycke-wall-clock-black__1061216_pe850323_s5.jpg", "https://www.ikea.com/in/en/p/kuttersmycke-wall-clock-black-60520516/"),
    ("VILJESTARK Vase, Clear Glass 17 cm", "decor", ["Minimalist", "Scandinavian"], "Clear glass", 99, "INR", 9.5, 9.5, 17, "https://www.ikea.com/in/en/images/products/viljestark-vase-clear-glass__0640433_pe699813_s5.jpg", "https://www.ikea.com/in/en/p/viljestark-vase-clear-glass-80338578/"),
]

VERIFIED_2026_12 = date(2026, 12, 2)
# Televisions (2026-12-02): added so "add a TV" in chat feedback recommends a real
# product. All from Vijay Sales; page price and image checked live on 2026-12-02.
# Dimensions are the retailer's with-stand figures (mm converted to cm).
CATALOG_TVS = [
    # NOTE: the page lists "product opened dimensions" without saying whether the stand is included.
    ("Sansui 80 cm (32 inch) HD Smart Google TV (JSC32HG5)", "tv", ["Modern", "Minimalist", "Contemporary"], "Black", 16490, "INR", 73.5, 18.0, 47.6, "https://vsprod.vijaysales.com/media/catalog/product/2/6/260678_1_.jpg", "https://www.vijaysales.com/p/260678/sansui-80-cm-32-inch-hd-smart-google-tv-hdr-dolby-audio-google-assistant-screen-sharing-60hz-refresh-rate-jsc32hg5"),
    ("LG 108 cm (43 inch) NanoCell 4K Ultra HD Smart TV (43NU885BPLA)", "tv", ["Modern", "Minimalist", "Contemporary"], "Black", 36490, "INR", 95.9, 20.0, 61.8, "https://vsprod.vijaysales.com/media/catalog/product/2/5/255982_1_.jpg", "https://www.vijaysales.com/p/P255982/255982/lg-108-cm-43-inch-nanocell-4k-ultra-hd-smart-tv-a7-ai-processor-4k-gen9-hdr10-hlg-60hz-native-refresh-rate-webos-smart-platform-ai-sound-slim-design-43nu885bpla"),
    ("LG UA8200 139 cm (55 inch) 4K Ultra HD AI TV (55UA82006LA)", "tv", ["Modern", "Minimalist", "Contemporary"], "Black", 46900, "INR", 123.6, 23.0, 78.0, "https://vsprod.vijaysales.com/media/catalog/product/2/4/246377n_1_.jpg", "https://www.vijaysales.com/p/246377/lg-ua8200-series-139cm-55-inch-4k-ultra-hd-ai-tv-webos-25-a7-ai-processor-4k-gen8-hdr10-hlg-allm-hgig-ai-chatbot-google-cast-a7-ai-sound-pro-dolby-atmos-55ua82006la-2025"),
    ("LG 164 cm (65 inch) evo C6 4K OLED Smart TV (OLED65C6XLA)", "tv", ["Modern", "Minimalist", "Contemporary"], "Black", 208990, "INR", 144.1, 23.0, 88.0, "https://vsprod.vijaysales.com/media/catalog/product/o/l/oled65c6xla_1.jpg", "https://www.vijaysales.com/p/255990/lg-164-cm-65-inch-evo-ai-c6-4k-ultra-hd-oled-smart-tv-a11-ai-processor-gen3-dolby-vision-atmos-120hz-refresh-rate-webos-26-ai-sound-pro-g-sync-amd-freesync-slim-design-oled65c6xla"),
]

CATALOG_BATCHES = [(VERIFIED, CATALOG_SEED), (VERIFIED_2026_11, CATALOG_ADDITIONS), (VERIFIED_2026_12, CATALOG_TVS)]


def seed(reset: bool) -> None:
    config = get_config()
    engine = init_engine(config.DATABASE_URL)
    with Session(engine) as db:
        if reset:
            deleted = db.query(FurnitureCatalogItem).delete()
            db.commit()
            print(f"Deleted {deleted} existing catalog rows.")

        known = {url for (url,) in db.query(FurnitureCatalogItem.product_url)}
        added = 0
        for verified, rows in CATALOG_BATCHES:
            for (name, category, styles, color, price, currency, w, d, h, image_url, product_url) in rows:
                if product_url in known:
                    continue
                known.add(product_url)
                added += 1
                db.add(
                    FurnitureCatalogItem(
                        name=name, category=category, style_tags=styles, color=color, price=price,
                        currency=currency, width_cm=w, depth_cm=d, height_cm=h, image_url=image_url,
                        product_url=product_url, price_verified_at=verified,
                        # data_source defaults to 'REAL' at the model level — not set here.
                    )
                )
        db.commit()

        total = db.query(FurnitureCatalogItem).count()
        real_count = db.query(FurnitureCatalogItem).filter_by(data_source="REAL").count()
        print(f"Added {added} rows. Catalog total: {total}. data_source='REAL' rows: {real_count}.")
        assert total == real_count, "Every catalog row must be stamped data_source='REAL' — invariant violated."


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="Delete all existing catalog rows before seeding.")
    args = parser.parse_args()
    seed(reset=args.reset)
