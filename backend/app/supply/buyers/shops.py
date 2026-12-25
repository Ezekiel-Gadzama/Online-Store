"""One buyer class per harvest / crossref store. Shared flow, shop-specific labels."""
from app.supply.buyers.base import BaseShopBuyer


class EnebaBuyer(BaseShopBuyer):
    store_id = "eneba"
    login_required = True
    buy_button_texts = ("Buy now", "Add to cart", "Купить")
    cart_url = "https://www.eneba.com/checkout/cart"


class GamivoBuyer(BaseShopBuyer):
    store_id = "gamivo"
    login_required = True
    buy_button_texts = ("Add to cart", "Buy now", "Kup teraz")


class G2aBuyer(BaseShopBuyer):
    store_id = "g2a"
    login_required = True
    buy_button_texts = ("Add to cart", "Buy now", "Dodaj do koszyka")
    cart_url = "https://www.g2a.com/page/cart"


class InstantGamingBuyer(BaseShopBuyer):
    store_id = "instant_gaming"
    buy_button_texts = ("Add to cart", "Buy now", "Purchase")
    cart_url = "https://www.instant-gaming.com/en/cart/"


class CdkeysBuyer(BaseShopBuyer):
    store_id = "cdkeys"
    buy_button_texts = ("Add To Cart", "Add to cart", "BUY NOW", "Buy now")
    cart_url = "https://www.cjs-cdkeys.com/cart.php"


class MmogaBuyer(BaseShopBuyer):
    store_id = "mmoga"
    login_required = True
    buy_button_texts = ("BUY", "Buy now", "In den Warenkorb")
    cart_url = "https://www.mmoga.com/shopping_cart.php"


class OffgamersBuyer(BaseShopBuyer):
    store_id = "offgamers"
    buy_button_texts = ("Buy Now", "Add to Cart")


class RechargeBuyer(BaseShopBuyer):
    store_id = "recharge"
    buy_button_texts = ("Buy now", "Continue", "Select")


class StartselectBuyer(BaseShopBuyer):
    store_id = "startselect"
    login_required = True
    buy_button_texts = ("Buy now", "Add to basket", "Add to cart", "Continue")
    cart_url = "https://startselect.com/gb-en/cart"


class SeagmBuyer(BaseShopBuyer):
    store_id = "seagm"
    login_required = True
    buy_button_texts = ("Buy Now",)


class PlayAsiaBuyer(BaseShopBuyer):
    store_id = "playasia"
    login_required = True
    buy_button_texts = ("Add to Cart", "ADD TO CART", "Buy", "Buy now")
    cart_url = "https://www.play-asia.com/cart/"


class HrkBuyer(BaseShopBuyer):
    store_id = "hrk"
    login_required = True
    buy_button_texts = ("Add to cart", "Buy now", "BUY NOW", "Add To Cart")
    cart_url = "https://www.hrkgame.com/en/cart/"


class DifmarkBuyer(BaseShopBuyer):
    store_id = "difmark"
    login_required = True
    buy_button_texts = ("Buy", "Add to cart", "Купить", "Add to Cart")
    cart_url = "https://difmark.com/en/cart"


class NuuvemBuyer(BaseShopBuyer):
    store_id = "nuuvem"
    login_required = True
    buy_button_texts = ("Comprar", "Buy", "Adicionar ao carrinho", "Add to cart")
    cart_url = "https://www.nuuvem.com/carrinho"


class DriffleBuyer(BaseShopBuyer):
    store_id = "driffle"
    login_required = True
    buy_button_texts = ("Add to Cart", "Add to cart", "Buy now", "ADD TO CART")
    cart_url = "https://driffle.com/cart"


class LoadedBuyer(BaseShopBuyer):
    store_id = "loaded"
    login_required = True
    buy_button_texts = ("Add to Cart", "Add to basket", "Add to cart", "Buy now")
    cart_url = "https://www.loaded.com/checkout/cart"


class K4gBuyer(BaseShopBuyer):
    store_id = "k4g"
    login_required = True
    # Real CTA is Polish "Kup z" (Buy with) -> redirects straight to PayPal.
    buy_button_texts = ("Kup z", "Buy with", "Add to cart", "Buy now")
    cart_url = "https://www.k4g.com/cart"


class ElectronicFirstBuyer(BaseShopBuyer):
    store_id = "electronicfirst"
    login_required = True
    buy_button_texts = ("Add to cart", "Add to Cart", "Buy now")
    cart_url = "https://www.electronicfirst.com/checkout/cart"


class GameflipBuyer(BaseShopBuyer):
    store_id = "gameflip"
    login_required = True
    # Real CTA is "BUY" -> opens a phone-OTP verification modal before payment.
    buy_button_texts = ("BUY", "Buy", "Buy Now", "Buy now")
    phone_verification_required = True


class GenericBuyer(BaseShopBuyer):
    def __init__(self, store_id: str):
        self.store_id = store_id


class KinguinBuyer(BaseShopBuyer):
    store_id = "kinguin"
    login_required = True
    # Real CTA is English "ADD TO CART" (page is bilingual); Polish fallback.
    buy_button_texts = ("Add to cart", "Dodaj do koszyka", "BUY FROM", "Buy now")
    cart_url = "https://www.kinguin.net/new-checkout/review"
    checkout_path = "/new-checkout/review"
    payment_section_selector = "#paymentSection"


HARVEST_BUYERS = {
    "eneba": EnebaBuyer,
    "gamivo": GamivoBuyer,
    "g2a": G2aBuyer,
    "instant_gaming": InstantGamingBuyer,
    "cdkeys": CdkeysBuyer,
    "mmoga": MmogaBuyer,
    "offgamers": OffgamersBuyer,
    "recharge": RechargeBuyer,
    "startselect": StartselectBuyer,
    "seagm": SeagmBuyer,
    "playasia": PlayAsiaBuyer,
    "hrk": HrkBuyer,
    "difmark": DifmarkBuyer,
    "nuuvem": NuuvemBuyer,
    "kinguin": KinguinBuyer,
    "driffle": DriffleBuyer,
    "loaded": LoadedBuyer,
    "k4g": K4gBuyer,
    "electronicfirst": ElectronicFirstBuyer,
    "gameflip": GameflipBuyer,
}


def buyer_for(store_id: str) -> BaseShopBuyer:
    cls = HARVEST_BUYERS.get(store_id)
    if cls:
        return cls()
    return GenericBuyer(store_id)
