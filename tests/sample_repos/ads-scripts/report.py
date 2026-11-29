from googleads import ad_manager
from google.ads.googleads.v19.services.types import google_ads_service
client = ad_manager.AdManagerClient.LoadFromStorage()
svc = client.GetService("ReportService", version="v202511")
URL = "https://googleads.googleapis.com/v23/customers/123/googleAds:search"
dv = build("displayvideo", "v3", credentials=creds)
cm = build('dfareporting', 'v5', credentials=creds)
# klaviyo
HEADERS = {"revision": "2025-04-15", "Authorization": "Klaviyo-API-Key x"}
