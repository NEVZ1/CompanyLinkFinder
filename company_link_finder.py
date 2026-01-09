import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import csv, threading, re
from urllib.parse import urljoin, urlparse, quote_plus

import requests
from bs4 import BeautifulSoup

SOCIAL_DOMAINS = {
    "linkedin": ["linkedin.com"],
    "instagram": ["instagram.com"],
    "facebook": ["facebook.com", "fb.com"],
    "x_twitter": ["x.com", "twitter.com"],
    "youtube": ["youtube.com", "youtu.be"],
}

CONTACT_HINTS = ["contact", "iletisim", "iletişim", "about", "hakk", "support"]

def normalize_url(u: str) -> str:
    u = (u or "").strip()
    if not u:
        return ""
    if not u.startswith(("http://", "https://")):
        u = "https://" + u
    return u

def same_domain(a: str, b: str) -> bool:
    try:
        return urlparse(a).netloc.lower() == urlparse(b).netloc.lower()
    except:
        return False

def fetch_html(url: str, timeout=15):
    headers = {"User-Agent": "Mozilla/5.0 (CompanyLinkFinder/1.0)"}
    r = requests.get(url, headers=headers, timeout=timeout, allow_redirects=True)
    r.raise_for_status()
    return r.url, r.text

def discover_contact_pages(soup: BeautifulSoup, base_url: str, max_pages=3):
    links = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        absu = urljoin(base_url, href).split("#")[0]
        if not absu.startswith(("http://", "https://")):
            continue
        if not same_domain(absu, base_url):
            continue
        p = (urlparse(absu).path or "").lower()
        if any(h in p for h in CONTACT_HINTS):
            links.append(absu)

    # de-dup preserve order
    seen, out = set(), []
    for u in links:
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out[:max_pages]

def extract_socials_from_page(soup: BeautifulSoup, page_url: str):
    found = {k: set() for k in SOCIAL_DOMAINS.keys()}
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        absu = urljoin(page_url, href)
        hlow = absu.lower()

        for key, domains in SOCIAL_DOMAINS.items():
            if any(d in hlow for d in domains):
                # strip tracking
                absu = absu.split("?")[0]
                found[key].add(absu)
    return found

def pick_best_linkedin(links):
    """
    Prefer company pages, fall back to any linkedin link.
    company page patterns often include:
      linkedin.com/company/
    """
    links = sorted(set(links))
    company = [u for u in links if "linkedin.com/company/" in u.lower()]
    if company:
        return company[0], "company"
    if links:
        return links[0], "other"
    return "", ""

def build_google_query(domain: str) -> str:
    # Manual/ethical: user can click and pick the right result
    q = f'site:linkedin.com/company {domain}'
    return "https://www.google.com/search?q=" + quote_plus(q)

def scrape_site_for_links(url: str, max_contact_pages: int = 2):
    url = normalize_url(url)
    if not url:
        return None

    result = {
        "website_input": url,
        "website_final": "",
        "linkedin_url": "",
        "linkedin_type": "",
        "instagram": "",
        "facebook": "",
        "x_twitter": "",
        "youtube": "",
        "contact_pages_checked": "",
        "google_search_for_linkedin": "",
        "error": "",
    }

    try:
        final_url, html = fetch_html(url)
        result["website_final"] = final_url
        soup = BeautifulSoup(html, "html.parser")

        socials_all = {k: set() for k in SOCIAL_DOMAINS.keys()}

        # homepage socials
        s1 = extract_socials_from_page(soup, final_url)
        for k, v in s1.items():
            socials_all[k].update(v)

        # check a couple of contact/about pages too (often holds socials)
        contact_pages = discover_contact_pages(soup, final_url, max_pages=max_contact_pages)
        checked = []
        for cp in contact_pages:
            try:
                cp_final, cp_html = fetch_html(cp)
                checked.append(cp_final)
                cp_soup = BeautifulSoup(cp_html, "html.parser")
                s2 = extract_socials_from_page(cp_soup, cp_final)
                for k, v in s2.items():
                    socials_all[k].update(v)
            except:
                continue

        result["contact_pages_checked"] = "; ".join(checked)

        linkedin, ltype = pick_best_linkedin(socials_all["linkedin"])
        result["linkedin_url"] = linkedin
        result["linkedin_type"] = ltype

        # other socials
        for k in ["instagram", "facebook", "x_twitter", "youtube"]:
            arr = sorted(socials_all[k])
            result[k] = "; ".join(arr)

        # fallback google query (manual)
        domain = urlparse(final_url).netloc
        result["google_search_for_linkedin"] = build_google_query(domain)

        return result

    except Exception as e:
        result["error"] = str(e)
        # still give search link based on input domain if possible
        try:
            domain = urlparse(url).netloc
            if domain:
                result["google_search_for_linkedin"] = build_google_query(domain)
        except:
            pass
        return result

# ---------------- UI ----------------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Company LinkedIn Finder")
        self.geometry("1050x650")

        self.urls = []
        self.rows = []

        top = ttk.Frame(self, padding=10)
        top.pack(fill="x")

        ttk.Label(top, text="Paste company websites (one per line):").grid(row=0, column=0, sticky="w")
        self.text = tk.Text(top, height=8)
        self.text.grid(row=1, column=0, columnspan=7, sticky="we", pady=(6, 10))

        ttk.Button(top, text="Import CSV", command=self.import_csv).grid(row=2, column=0, sticky="w")
        ttk.Button(top, text="Load From Text", command=self.load_from_text).grid(row=2, column=1, sticky="w", padx=6)

        ttk.Label(top, text="Contact pages/site:").grid(row=2, column=2, sticky="e")
        self.max_pages_var = tk.StringVar(value="2")
        ttk.Entry(top, textvariable=self.max_pages_var, width=5).grid(row=2, column=3, sticky="w", padx=6)

        self.run_btn = ttk.Button(top, text="Run", command=self.run)
        self.run_btn.grid(row=2, column=4, sticky="w", padx=6)

        self.export_btn = ttk.Button(top, text="Export CSV", command=self.export_csv, state="disabled")
        self.export_btn.grid(row=2, column=5, sticky="w", padx=6)

        self.open_google_btn = ttk.Button(top, text="Open Google Search (selected row)", command=self.open_google, state="disabled")
        self.open_google_btn.grid(row=2, column=6, sticky="w", padx=6)

        top.columnconfigure(0, weight=1)

        mid = ttk.Frame(self, padding=(10, 0))
        mid.pack(fill="both", expand=True)

        cols = (
            "website_final","linkedin_url","linkedin_type",
            "instagram","facebook","x_twitter","youtube",
            "google_search_for_linkedin","error"
        )
        self.table = ttk.Treeview(mid, columns=cols, show="headings", height=16)
        for c in cols:
            self.table.heading(c, text=c)
            self.table.column(c, width=200 if c in ("website_final","linkedin_url","google_search_for_linkedin") else 130)

        self.table.pack(fill="both", expand=True)

        bottom = ttk.Frame(self, padding=10)
        bottom.pack(fill="x")
        self.status = ttk.Label(bottom, text="Ready.")
        self.status.pack(side="left")

        self.table.bind("<<TreeviewSelect>>", lambda e: self.on_select())

    def set_status(self, s: str):
        self.status.config(text=s)
        self.update_idletasks()

    def import_csv(self):
        path = filedialog.askopenfilename(filetypes=[("CSV files", "*.csv")])
        if not path:
            return
        urls = []
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            for row in reader:
                for cell in row:
                    cell = (cell or "").strip()
                    if cell and ("." in cell):
                        urls.append(cell)
        self.urls = urls
        self.set_status(f"Loaded {len(self.urls)} URLs from CSV.")

    def load_from_text(self):
        raw = self.text.get("1.0", "end").strip()
        self.urls = [line.strip() for line in raw.splitlines() if line.strip()]
        self.set_status(f"Loaded {len(self.urls)} URLs from text.")

    def on_select(self):
        sel = self.table.selection()
        self.open_google_btn.config(state="normal" if sel else "disabled")

    def open_google(self):
        sel = self.table.selection()
        if not sel:
            return
        item = sel[0]
        values = self.table.item(item, "values")
        # google_search_for_linkedin is 8th column in our display order
        google_url = values[7] if len(values) > 7 else ""
        if not google_url:
            messagebox.showinfo("No link", "No google search URL available for this row.")
            return
        try:
            import webbrowser
            webbrowser.open(google_url)
        except Exception as e:
            messagebox.showerror("Open failed", str(e))

    def run(self):
        if not self.urls:
            messagebox.showerror("No input", "Paste websites or import a CSV first.")
            return
        try:
            max_pages = int(self.max_pages_var.get().strip())
        except:
            max_pages = 2

        # clear
        self.rows = []
        for item in self.table.get_children():
            self.table.delete(item)

        self.run_btn.config(state="disabled")
        self.export_btn.config(state="disabled")
        self.open_google_btn.config(state="disabled")

        def worker():
            total = len(self.urls)
            for i, u in enumerate(self.urls, start=1):
                self.set_status(f"{i}/{total} scanning: {u}")
                row = scrape_site_for_links(u, max_contact_pages=max_pages)
                if row:
                    self.rows.append(row)
                    vals = (
                        row.get("website_final",""),
                        row.get("linkedin_url",""),
                        row.get("linkedin_type",""),
                        row.get("instagram",""),
                        row.get("facebook",""),
                        row.get("x_twitter",""),
                        row.get("youtube",""),
                        row.get("google_search_for_linkedin",""),
                        row.get("error",""),
                    )
                    self.table.insert("", "end", values=vals)

            self.set_status(f"Done. Processed {len(self.rows)} sites.")
            self.run_btn.config(state="normal")
            self.export_btn.config(state="normal")

        threading.Thread(target=worker, daemon=True).start()

    def export_csv(self):
        if not self.rows:
            messagebox.showerror("No results", "Run first.")
            return
        save_path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV files", "*.csv")])
        if not save_path:
            return

        headers = [
            "website_input","website_final","linkedin_url","linkedin_type",
            "instagram","facebook","x_twitter","youtube",
            "contact_pages_checked","google_search_for_linkedin","error"
        ]
        with open(save_path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=headers)
            w.writeheader()
            for r in self.rows:
                w.writerow({h: r.get(h, "") for h in headers})

        messagebox.showinfo("Exported", f"Saved:\n{save_path}")

if __name__ == "__main__":
    App().mainloop()
