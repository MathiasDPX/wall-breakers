import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


# Windows 11, Chrome 159
DEFAULT_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36"


class HttpClient:
    def __init__(self, timeout=5, retries=2, pool_size=16, headers=None):
        self.timeout = timeout
        self.session = requests.Session()
        
        retry = Retry(
            total=retries,
            backoff_factor=0.5, # 0.5s, 1s...
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=("GET", "HEAD")
        )
        
        adapter = HTTPAdapter(
            max_retries=retry,
            pool_connections=pool_size,
            pool_maxsize=pool_size
        )
        
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)
        
        self.session.headers.update({"User-Agent": DEFAULT_UA, **(headers or {})})
        
    def request(self, method, url, raise_for_status=True, **kwargs):
        kwargs.setdefault("timeout", self.timeout)
        
        r = self.session.request(method, url, **kwargs)
        if raise_for_status:
            r.raise_for_status()
        
        return r
    
    def get(self, url, **kwargs):
        return self.request("GET", url, **kwargs)
    
    def post(self, url, **kwargs):
        return self.request("POST", url, **kwargs)
        
    
    
http = HttpClient()