import csv
import time
import re
import os
from bs4 import BeautifulSoup
import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains

class FlipkartScraper:
    def __init__(self, output_dir="data"):
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)
    
    def safe_text(self, parent, selectors, default="N/A"):
        for selector in selectors:
            elements = parent.find_elements(By.CSS_SELECTOR, selector)
            for el in elements:
                text = el.text.strip()
                if text:
                    return text
        return default
    
    
    def get_top_reviews(self, product_url, count=2):
        

        def build_review_url(url):
            itm_match = re.search(r"/p/(itm[0-9A-Za-z]+)", url)
            pid_match = re.search(r"[?&]pid=([A-Z0-9]+)", url)

            if not itm_match or not pid_match:
                return None

            itm_id = itm_match.group(1)
            pid = pid_match.group(1)

            base = url.split("?")[0]  # remove query params
            review_base = base.replace("/p/", "/product-reviews/")
            return f"{review_base}?pid={pid}"

        options = uc.ChromeOptions()
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-blink-features=AutomationControlled")

        driver = None
        try:
            driver = uc.Chrome(
                options=options,
                use_subprocess=True,
                version_main=145
            )

            if not product_url.startswith("http"):
                return "No reviews found"

            review_url = build_review_url(product_url)
            print("DEBUG review_url:", review_url)

            if not review_url:
                return "No reviews found"

            driver.get(review_url)
            time.sleep(5)

            # close popup if present
            try:
                popup_buttons = driver.find_elements(By.XPATH, "//button[contains(., '✕')]")
                if popup_buttons:
                    popup_buttons[0].click()
                    time.sleep(2)
            except Exception:
                pass

            # scroll to load review cards
            for _ in range(5):
                driver.execute_script("window.scrollBy(0, 1200);")
                time.sleep(1.5)

            print("DEBUG current_url:", driver.current_url)
            print("DEBUG title:", driver.title)

            reviews = []
            seen = set()

            
            review_bodies = driver.find_elements(By.XPATH, "//div[contains(@class,'css-146c3p1')]//span")
         
            print("DEBUG review_bodies:", len(review_bodies))

            
            for body_el in review_bodies:
                try:
                    body = body_el.text.strip()
                    if not body or len(body) < 15:
                        continue

                    card = body_el.find_element(By.XPATH, "./ancestor::div[contains(@class,'fWi7J_')][1]")
                    card_text = card.text.strip()
                    lines = [x.strip() for x in card_text.split("\n") if x.strip()]

                    cleaned = []
                    for line in lines:
                        lower = line.lower()

                        if (
                            lower.startswith("review for:")
                            or "verified purchase" in lower
                            or "helpful for" in lower
                            or re.fullmatch(r"\d+(\.\d+)?", line)   # 5 or 4.5
                            or line == "•"
                            or re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\b", lower)
                        ):
                            continue

                        cleaned.append(line)

                    title = ""
                    body_text = ""

                    for i, line in enumerate(cleaned):
                        if line == body:
                            body_text = line
                            if i > 0:
                                title = cleaned[i - 1]
                            break

                    if not body_text:
                        body_text = body

                    # if title is missing or too long, skip title
                    if not title or len(title) > 80:
                        review_text = body_text
                    else:
                        review_text = f"{title}: {body_text}"

                    if review_text not in seen:
                        reviews.append(review_text)
                        seen.add(review_text)

                    if len(reviews) >= count:
                        break

                except Exception as e:
                    print("DEBUG parse error:", e)
                    continue
            return " || ".join(reviews) if reviews else "No reviews found"

        except Exception as e:
            print(f"Error in get_top_reviews: {e}")
            return "No reviews found"

        finally:
            if driver is not None:
                try:
                    driver.quit()
                except Exception:
                    pass
        
    
    def scrape_flipkart_products(self, query, max_products=1, review_count=2):
        options = uc.ChromeOptions()
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-blink-features=AutomationControlled")

        driver = None
        try:
            driver = uc.Chrome(
                options=options,
                use_subprocess=True,
                version_main=145
            )

            search_url = f"https://www.flipkart.com/search?q={query.replace(' ', '+')}"  #get request
            driver.get(search_url)
            time.sleep(5)

            try:
                popup_buttons = driver.find_elements(By.XPATH, "//button[contains(., '✕')]")
                if popup_buttons:
                    popup_buttons[0].click()
            except Exception:
                pass

            time.sleep(3)

            products = []
            items = driver.find_elements(By.CSS_SELECTOR, "div[data-id]")

            for idx, item in enumerate(items, start=1):
                if len(products) >= max_products:
                    break

                try:
                    text = item.text.strip()
                    lines = [line.strip() for line in text.split("\n") if line.strip()]

                    print(f"\nDEBUG item #{idx}")
                    print("DEBUG raw item text:", text[:1000])

                    title = "N/A"
                    rating = "N/A"
                    total_reviews = "N/A"
                    price = "N/A"
                    product_id = "N/A"
                    product_link = "N/A"

                    # TITLE: first meaningful product-name line
                    for line in lines:
                        if (
                            "Add to Compare" not in line
                            and "Currently unavailable" not in line
                            and "Ratings &" not in line
                            and "Reviews" not in line
                            and "ROM" not in line
                            and "Display" not in line
                            and "Camera" not in line
                            and "Processor" not in line
                            and "Warranty" not in line
                            and not line.startswith("₹")
                            and "Bank Offer" not in line
                            and "Only" not in line
                            and len(line) > 10
                        ):
                            title = line
                            break

                    # PRICE
                    for line in lines:
                        if line.startswith("₹"):
                            price = line
                            break

                    # RATING + REVIEWS
                    for line in lines:
                        if "Ratings &" in line and "Reviews" in line:
                            # example: 4.51,276 Ratings & 100 Reviews
                            m = re.match(r"([0-9.]+)", line)
                            if m:
                                rating = m.group(1)

                            r = re.search(r"&\s*([\d,]+)\s*Reviews", line)
                            if r:
                                total_reviews = r.group(1)
                            break

                    # LINK + PRODUCT ID
                    links = item.find_elements(By.XPATH, ".//a[contains(@href, '/p/')]")
                    print("DEBUG links found:", len(links))

                    if links:
                        href = links[0].get_attribute("href")
                        print("DEBUG href:", href)

                        if href:
                            product_link = href if href.startswith("http") else "https://www.flipkart.com" + href
                            pid_match = re.search(r"(itm[0-9A-Za-z]+)", href)
                            if pid_match:
                                product_id = pid_match.group(1)

                    print("DEBUG parsed title:", title)
                    print("DEBUG parsed price:", price)
                    print("DEBUG parsed rating:", rating)
                    print("DEBUG total_reviews:", total_reviews)
                    print("DEBUG product_id:", product_id)
                    print("DEBUG product_link:", product_link)

                    if title == "N/A" or product_link == "N/A":
                        print("DEBUG skipping because title/product_link missing")
                        continue

                    print("Fetching reviews from:", product_link)
                    top_reviews = self.get_top_reviews(product_link, count=review_count) if product_link != "N/A" else "No reviews found"
                    print("Top reviews:", top_reviews)

                    products.append([
                        product_id,
                        title,
                        rating,
                        total_reviews,
                        price,
                        top_reviews
                    ])

                except Exception as e:
                    print(f"Error occurred while processing item #{idx}: {e}")
                    continue

            print("DEBUG final products count:", len(products))
            return products

        except Exception as e:
            print(f"Error in scrape_flipkart_products: {e}")
            return []

        finally:
            if driver is not None:
                try:
                    driver.quit()
                except Exception:
                    pass


    def save_to_csv(self, data, filename="product_reviews.csv"):
        """Save the scraped product reviews to a CSV file."""
        if os.path.isabs(filename):
            path = filename
        elif os.path.dirname(filename):  # filename includes subfolder like 'data/product_reviews.csv'
            path = filename
            os.makedirs(os.path.dirname(path), exist_ok=True)
        else:
            # plain filename like 'output.csv'
            path = os.path.join(self.output_dir, filename)

        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["product_id", "product_title", "rating", "total_reviews", "price", "top_reviews"])
            writer.writerows(data)
        