import requests
from urllib.parse import urlparse

def local_woocommerce_check(site):
    """
    Checks a WooCommerce site for CAPTCHA or Cloudflare protection by simulating an add-to-cart and checkout.

    Returns a dict with keys:
      - status: 'success' or 'error'
      - message: error message if status is 'error'
      - captcha: { present: bool, required: False, type: 'NO CAPTCHA'|'HAS CAPTCHA'|'CloudFlare' }
      - domain: cleaned domain string
      - payment_methods: list of detected methods
      - site_type: 'woocom'
    """
    headers = {
        'User-Agent': (
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
            'AppleWebKit/537.36 (KHTML, like Gecko) '
            'Chrome/133.0.0.0 Safari/537.36'
        )
    }

    parsed = urlparse(site)
    domain = parsed.netloc or parsed.path

    session = requests.Session()
    session.headers.update(headers)

    def detect_captcha(html: str) -> bool:
        keywords = ['captcha', 'recaptcha', 'cf-turnstile', 'h-captcha']
        return any(k in html.lower() for k in keywords)

    def detect_cloudflare(html: str) -> bool:
        keywords = [
            'cloudflare', 'cf-challenge', 'cf-bm', 'cloudflare-static',
            'gw-tweemax', 'cf-ray', 'cf-captcha', 'cfturnstile-woo',
            'cfturnstile-js'
        ]
        return any(k in html.lower() for k in keywords)

    try:
        # 1) Fetch cart data
        r = session.get(f"https://{domain}/wp-json/wc/store/cart", timeout=60)
        try:
            cart_data = r.json()
        except ValueError:
            return {'status': 'error', 'message': 'Invalid JSON Response'}

        payment_methods = [m for m in cart_data.get('payment_methods', []) if m]
        if not payment_methods:
            return {'status': 'error', 'message': 'No payment method detected or not a WooCommerce website'}

        # 2) Fetch products to find an add-to-cart URL / product ID
        r = session.get(f"https://{domain}/wp-json/wc/store/products/", timeout=60)
        try:
            products = r.json()
        except ValueError:
            return {'status': 'error', 'message': 'Invalid JSON Response'}

        product_id = None
        for product in products:
            url = product.get('add_to_cart', {}).get('url', '')
            if url.startswith('?add-to-cart=') or '?add-to-cart=' in url:
                product_id = url.split('add-to-cart=')[-1]
                break
        if not product_id and products:
            product_id = str(products[0].get('id'))
        if not product_id:
            return {'status': 'error', 'message': 'Could not find product to add to cart.'}

        # 3) Simulate add to cart and visit checkout
        session.get(f"https://{domain}/?add-to-cart={product_id}")
        session.post(
            f"https://{domain}/?wc-ajax=add_to_cart",
            data={'product_id': product_id, 'quantity': 1}
        )
        r = session.get(f"https://{domain}/checkout", timeout=60)
        html = r.text

        if 'Your cart is currently empty.' in html:
            return {'status': 'error', 'message': 'ATC Error'}

        has_captcha = detect_captcha(html)
        has_cloudflare = detect_cloudflare(html)
        cap_type = 'CloudFlare' if has_cloudflare else ('HAS CAPTCHA' if has_captcha else 'NO CAPTCHA')

        return {
            'status': 'success',
            'captcha': {'present': bool(has_captcha or has_cloudflare), 'required': False, 'type': cap_type},
            'domain': domain,
            'payment_methods': payment_methods,
            'site_type': 'woocom'
        }

    except Exception as e:
        msg = str(e)
        if 'getaddrinfo failed' in msg or 'NameResolutionError' in msg:
            return {'status': 'error', 'message': 'Domain could not be resolved or does not exist'}
        if 'Max retries exceeded' in msg:
            return {'status': 'error', 'message': 'Connection failed: Too many retries'}
        return {'status': 'error', 'message': msg}

"""
if __name__ == "__main__":
    test_sites = [
        "https://woocommerce.com",             # should be Woo
        "https://google.com",                  # not Woo
        "https://invalid-url-123456789.com",   # invalid domain
        "https://example.com",                 # not Woo
    ]

    for i, site in enumerate(test_sites, 1):
        print(f"\n--- Test #{i}: {site} ---")
        result = local_woocommerce_check(site)
        print("Response:", result)

        # Check if message is JSON decoding issue
        msg = result.get("message", "")
        if isinstance(msg, str) and "Expecting value" in msg:
            print("🔁 Replacing decode error with friendly message.")
            result["message"] = "Invalid JSON Response"
            print("Updated Response:", result) """