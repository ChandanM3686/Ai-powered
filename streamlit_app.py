import streamlit as st
import requests
import re
import csv
import io
import asyncio
import aiohttp
from datetime import datetime
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from collections import defaultdict, namedtuple
import google.generativeai as genai

# Configure Gemini
GENAI_API_KEY = "AIzaSyD3FfZW4oj1w1Q9T5aCUi_QZmeLJInkkqE"
MAPS_API_KEY = "AIzaSyDrLHe1dTTc78XG7lznF0fWF0o5uKR6HXA"
genai.configure(api_key=GENAI_API_KEY)
model = genai.GenerativeModel('gemini-2.5-flash')

# Suggest industry/location based on product
def suggest_industry_location(product):
    try:
        prompt = f"""
Based on the following product/service description, suggest the most relevant target industries and locations for B2B lead generation:

Product/Service: {product}

Provide your response in this exact format:

SUGGESTED INDUSTRIES: [List 3-5 specific industries that would be most interested in this product/service, separated by commas]
SUGGESTED LOCATIONS: [List 3-5 specific cities or regions in India where demand for this product/service would be highest, separated by commas]
REASONING: [Brief explanation of why these industries and locations are good targets]
"""
        response = model.generate_content(prompt)
        response_text = response.text.strip()

        industries_match = re.search(r'SUGGESTED INDUSTRIES:\s*(.+?)\n', response_text, re.IGNORECASE | re.DOTALL)
        locations_match = re.search(r'SUGGESTED LOCATIONS:\s*(.+?)\n', response_text, re.IGNORECASE | re.DOTALL)
        reasoning_match = re.search(r'REASONING:\s*(.+)', response_text, re.IGNORECASE | re.DOTALL)

        industries = industries_match.group(1).strip() if industries_match else ""
        locations = locations_match.group(1).strip() if locations_match else ""
        reasoning = reasoning_match.group(1).strip() if reasoning_match else ""

        return {
            'industries': industries,
            'locations': locations,
            'reasoning': reasoning
        }
    except Exception as e:
        print(f"Error generating suggestions: {e}")
        return {
            'industries': "",
            'locations': "",
            'reasoning': "Unable to generate suggestions at this time."
        }

async def extract_emails_from_website(session, url):
    try:
        async with session.get(url, timeout=10) as response:
            if response.status != 200:
                return []
            html = await response.text()
            emails = set(re.findall(r"[\w\.-]+@[\w\.-]+", html))
            return list(emails)
    except:
        return []

async def fetch_leads(industry, location, product_info):
    base_url = "https://maps.googleapis.com/maps/api/place/textsearch/json"
    query = f"{industry} in {location}"
    params = {
        "query": query,
        "key": MAPS_API_KEY
    }
    response = requests.get(base_url, params=params)
    places = response.json().get("results", [])

    leads = []
    async with aiohttp.ClientSession() as session:
        tasks = []
        for place in places:
            website = None
            place_id = place.get("place_id")
            details_url = "https://maps.googleapis.com/maps/api/place/details/json"
            details_params = {
                "place_id": place_id,
                "fields": "name,formatted_address,website,formatted_phone_number,rating,user_ratings_total,opening_hours,geometry",
                "key": MAPS_API_KEY
            }
            details_resp = requests.get(details_url, params=details_params)
            details = details_resp.json().get("result", {})
            website = details.get("website")

            task = extract_emails_from_website(session, website) if website else asyncio.sleep(0)
            tasks.append((place, details, website, task))

        email_results = await asyncio.gather(*(t[-1] for t in tasks))

        for idx, (place, details, website, _) in enumerate(tasks):
            emails = ", ".join(email_results[idx]) if website else ""
            leads.append({
                'Company Name': place.get("name"),
                'Address': place.get("formatted_address"),
                'Website': website or "",
                'Phone Number': details.get("formatted_phone_number", ""),
                'Business Type': industry,
                'Buyer Probability': '',
                'Google Rating': f"{details.get('rating', '-')}/5 ({details.get('user_ratings_total', '-')})",
                'Business Status': 'OPERATIONAL',
                'Reason': 'Matched search query',
                'Source': 'Google Maps API',
                'Website Status': 'Reachable' if website else 'Unavailable',
                'Emails': emails,
                'Rating Label': '',
                'Opening Hours': ", ".join(details.get("opening_hours", {}).get("weekday_text", [])),
                'Latitude': details.get("geometry", {}).get("location", {}).get("lat"),
                'Longitude': details.get("geometry", {}).get("location", {}).get("lng"),
            })
    return leads

# --- Streamlit UI ---
st.set_page_config(page_title="AI Lead Generator", layout="wide")
st.title("AI-Powered B2B Lead Generator")

with st.expander("🔍 Need Suggestions for Industry/Location?"):
    product_input = st.text_area("Describe your product/service")
    if st.button("Suggest Target Industries and Locations"):
        if not product_input.strip():
            st.warning("Please enter a product description.")
        else:
            with st.spinner("Generating suggestions..."):
                suggestions = suggest_industry_location(product_input)
            st.markdown(f"**Suggested Industries:** {suggestions['industries']}")
            st.markdown(f"**Suggested Locations:** {suggestions['locations']}")
            st.markdown(f"**Reasoning:** {suggestions['reasoning']}")

st.subheader("📌 Lead Generation")
with st.form("lead_form"):
    industry = st.text_input("Target Industry", "Electronics")
    location = st.text_input("Location (City/Area)", "Delhi")
    product_info = st.text_area("Your Product Info", "We offer smart electronic sensors for automation.")
    submit = st.form_submit_button("Generate Leads")

if submit:
    if not industry or not location:
        st.error("Please provide both industry and location.")
    else:
        with st.spinner("Finding and analyzing leads..."):
            results = asyncio.run(fetch_leads(industry, location, product_info))

        if not results:
            st.warning("No leads found. Try refining your inputs.")
        else:
            st.success(f"{len(results)} leads generated.")
            df_data = []
            for lead in results:
                st.markdown(f"### {lead['Company Name']}")
                st.write(f"📍 {lead['Address']}")
                st.write(f"🌐 {lead['Website']} | 📞 {lead['Phone Number']}")
                st.write(f"⭐ {lead['Google Rating']} | 📧 {lead['Emails']}")
                st.write(f"💡 Reason: {lead['Reason']}")
                st.divider()
                df_data.append(lead)

            if st.button("📥 Download CSV"):
                output = io.StringIO()
                fieldnames = ['Company Name', 'Address', 'Website', 'Phone Number', 'Business Type', 'Google Rating',
                              'Business Status', 'Buyer Probability', 'Reason', 'Source', 'Website Status',
                              'Emails', 'Rating Label', 'Opening Hours', 'Latitude', 'Longitude']
                writer = csv.DictWriter(output, fieldnames=fieldnames)
                writer.writeheader()
                for row in df_data:
                    writer.writerow({key: row.get(key, '') for key in fieldnames})

                st.download_button(
                    label="Download Lead CSV",
                    data=output.getvalue().encode('utf-8'),
                    file_name=f"leads_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                    mime='text/csv'
                )
