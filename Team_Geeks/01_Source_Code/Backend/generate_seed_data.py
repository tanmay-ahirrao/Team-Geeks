import csv
import random
from datetime import datetime, timedelta

def generate_data():
    # 1. Department Directory (20 records)
    departments = [
        {"department_id": "DEPT_01", "department_name": "Public Works Department (PWD)", "service_scope": "Roads, bridges, public buildings", "jurisdiction_type": "District", "jurisdiction_mapping": "Nanded District", "contact_email_demo": "pwd.nanded@demo.gov.in", "contact_channel": "EMAIL_AND_WEBHOOK", "mock_webhook_id": "wh_pwd_01"},
        {"department_id": "DEPT_02", "department_name": "Municipal Water Supply Board", "service_scope": "Water pipelines, tankers, drinking water supply", "jurisdiction_type": "Urban", "jurisdiction_mapping": "Nanded City & Talukas", "contact_email_demo": "water.nanded@demo.gov.in", "contact_channel": "WEBHOOK", "mock_webhook_id": "wh_water_02"},
        {"department_id": "DEPT_03", "department_name": "Maharashtra State Electricity Board (MSEDCL)", "service_scope": "Power supply, transformers, street lighting", "jurisdiction_type": "District", "jurisdiction_mapping": "Nanded District", "contact_email_demo": "msedcl.nanded@demo.gov.in", "contact_channel": "WEBHOOK", "mock_webhook_id": "wh_msedcl_03"},
        {"department_id": "DEPT_04", "department_name": "Public Health Department", "service_scope": "Hospitals, PHCs, epidemic control, sanitation", "jurisdiction_type": "District", "jurisdiction_mapping": "Nanded District", "contact_email_demo": "health.nanded@demo.gov.in", "contact_channel": "EMAIL", "mock_webhook_id": "wh_health_04"},
        {"department_id": "DEPT_05", "department_name": "Solid Waste Management & Sanitation", "service_scope": "Garbage collection, drainage cleaning, public toilets", "jurisdiction_type": "Urban/Rural", "jurisdiction_mapping": "Nanded Municipal Corp", "contact_email_demo": "sanitation.nanded@demo.gov.in", "contact_channel": "WEBHOOK", "mock_webhook_id": "wh_sanit_05"},
        {"department_id": "DEPT_06", "department_name": "Women and Child Development Department", "service_scope": "Women safety, child welfare, anganwadi centers", "jurisdiction_type": "District", "jurisdiction_mapping": "Nanded District", "contact_email_demo": "wcd.nanded@demo.gov.in", "contact_channel": "CONFIDENTIAL_EMAIL", "mock_webhook_id": "wh_wcd_06"},
        {"department_id": "DEPT_07", "department_name": "District Police Administration", "service_scope": "Law and order, civic safety, cyber harassment", "jurisdiction_type": "District", "jurisdiction_mapping": "Nanded District Police", "contact_email_demo": "police.nanded@demo.gov.in", "contact_channel": "SECURE_DISPATCH", "mock_webhook_id": "wh_police_07"},
        {"department_id": "DEPT_08", "department_name": "Revenue and Land Records (Tehsildar)", "service_scope": "Land disputes, 7/12 extract, mutation entries", "jurisdiction_type": "Taluka", "jurisdiction_mapping": "All Nanded Talukas", "contact_email_demo": "revenue.nanded@demo.gov.in", "contact_channel": "WEBHOOK", "mock_webhook_id": "wh_rev_08"},
        {"department_id": "DEPT_09", "department_name": "Urban Planning and Encroachment", "service_scope": "Illegal constructions, footpaths, encroachment", "jurisdiction_type": "Urban", "jurisdiction_mapping": "Nanded City", "contact_email_demo": "encroach.nanded@demo.gov.in", "contact_channel": "WEBHOOK", "mock_webhook_id": "wh_enc_09"},
        {"department_id": "DEPT_10", "department_name": "Food and Civil Supplies (PDS)", "service_scope": "Ration shops, food grain distribution, quota complaints", "jurisdiction_type": "District", "jurisdiction_mapping": "Nanded District", "contact_email_demo": "pds.nanded@demo.gov.in", "contact_channel": "EMAIL", "mock_webhook_id": "wh_pds_10"},
        {"department_id": "DEPT_11", "department_name": "School and Higher Education Dept", "service_scope": "Government schools, mid-day meals, teacher attendance", "jurisdiction_type": "District", "jurisdiction_mapping": "Nanded District", "contact_email_demo": "edu.nanded@demo.gov.in", "contact_channel": "EMAIL", "mock_webhook_id": "wh_edu_11"},
        {"department_id": "DEPT_12", "department_name": "Social Welfare & Justice Dept", "service_scope": "Scholarships, pension schemes, caste certificates", "jurisdiction_type": "District", "jurisdiction_mapping": "Nanded District", "contact_email_demo": "socialwelfare.nanded@demo.gov.in", "contact_channel": "WEBHOOK", "mock_webhook_id": "wh_soc_12"},
        {"department_id": "DEPT_13", "department_name": "Agriculture and Farmer Welfare", "service_scope": "Crop insurance, fertilizer subsidy, seeds, drip irrigation", "jurisdiction_type": "Rural", "jurisdiction_mapping": "Nanded Rural", "contact_email_demo": "agri.nanded@demo.gov.in", "contact_channel": "EMAIL", "mock_webhook_id": "wh_agri_13"},
        {"department_id": "DEPT_14", "department_name": "Transport & RTO Office", "service_scope": "Public bus transport, auto fares, vehicle fitness", "jurisdiction_type": "District", "jurisdiction_mapping": "Nanded RTO", "contact_email_demo": "rto.nanded@demo.gov.in", "contact_channel": "WEBHOOK", "mock_webhook_id": "wh_rto_14"},
        {"department_id": "DEPT_15", "department_name": "Anti-Corruption Bureau Vigilance Wing", "service_scope": "Bribery, graft, official misconduct", "jurisdiction_type": "State/District", "jurisdiction_mapping": "Nanded Division", "contact_email_demo": "acb.nanded@demo.gov.in", "contact_channel": "SECURE_DISPATCH", "mock_webhook_id": "wh_acb_15"},
        {"department_id": "DEPT_16", "department_name": "Animal Husbandry and Stray Animal Wing", "service_scope": "Stray dog sterilization, cattle nuisance, rabies watch", "jurisdiction_type": "Urban/Rural", "jurisdiction_mapping": "Nanded Municipal Corp", "contact_email_demo": "animal.nanded@demo.gov.in", "contact_channel": "WEBHOOK", "mock_webhook_id": "wh_anim_16"},
        {"department_id": "DEPT_17", "department_name": "Disaster Management & Fire Services", "service_scope": "Fire hazard, waterlogging rescue, tree falls", "jurisdiction_type": "District", "jurisdiction_mapping": "Nanded District", "contact_email_demo": "fire.nanded@demo.gov.in", "contact_channel": "EMERGENCY_DISPATCH", "mock_webhook_id": "wh_fire_17"},
        {"department_id": "DEPT_18", "department_name": "Pollution Control Board", "service_scope": "Industrial effluent, noise pollution, burning waste", "jurisdiction_type": "Regional", "jurisdiction_mapping": "Marathwada Region", "contact_email_demo": "pollution.nanded@demo.gov.in", "contact_channel": "EMAIL", "mock_webhook_id": "wh_pol_18"},
        {"department_id": "DEPT_19", "department_name": "Parks and Tree Authority", "service_scope": "Dangerous tree trimming, garden maintenance", "jurisdiction_type": "Urban", "jurisdiction_mapping": "Nanded City", "contact_email_demo": "parks.nanded@demo.gov.in", "contact_channel": "WEBHOOK", "mock_webhook_id": "wh_park_19"},
        {"department_id": "DEPT_20", "department_name": "District Grievance Redressal Cell", "service_scope": "Supervisory escalation, inter-departmental mediation", "jurisdiction_type": "District", "jurisdiction_mapping": "Collector Office Nanded", "contact_email_demo": "collector.grievance@demo.gov.in", "contact_channel": "WEBHOOK", "mock_webhook_id": "wh_coll_20"},
    ]

    with open(r'C:\Users\tanma\.gemini\antigravity\scratch\shikayat-hackfusion\prototype\data\department_directory.csv', 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(departments[0].keys()))
        writer.writeheader()
        writer.writerows(departments)

    # 2. Category Master (30 records)
    categories = [
        # Roads / PWD
        {"category_id": "CAT_01", "category": "Roads & Bridges", "subcategory": "Potholes on Major Road", "responsible_department_id": "DEPT_01", "default_assignee": "Executive Engineer Roads", "sla_days": 7, "sensitive": False, "identity_hiding": False, "default_priority": "MEDIUM", "auto_resolution_allowed": True},
        {"category_id": "CAT_02", "category": "Roads & Bridges", "subcategory": "Road Cave-in / Collapse", "responsible_department_id": "DEPT_01", "default_assignee": "Superintending Engineer PWD", "sla_days": 2, "sensitive": False, "identity_hiding": False, "default_priority": "CRITICAL", "auto_resolution_allowed": False},
        {"category_id": "CAT_03", "category": "Roads & Bridges", "subcategory": "Unfinished Speed Breaker without Markings", "responsible_department_id": "DEPT_01", "default_assignee": "Assistant Engineer Roads", "sla_days": 5, "sensitive": False, "identity_hiding": False, "default_priority": "MEDIUM", "auto_resolution_allowed": True},
        # Water Supply
        {"category_id": "CAT_04", "category": "Water Supply", "subcategory": "Contaminated Drinking Water", "responsible_department_id": "DEPT_02", "default_assignee": "Water Quality Inspector", "sla_days": 2, "sensitive": False, "identity_hiding": False, "default_priority": "HIGH", "auto_resolution_allowed": False},
        {"category_id": "CAT_05", "category": "Water Supply", "subcategory": "Pipeline Leakage / Burst", "responsible_department_id": "DEPT_02", "default_assignee": "Distribution Junior Engineer", "sla_days": 3, "sensitive": False, "identity_hiding": False, "default_priority": "HIGH", "auto_resolution_allowed": True},
        {"category_id": "CAT_06", "category": "Water Supply", "subcategory": "Irregular Water Timing / Low Pressure", "responsible_department_id": "DEPT_02", "default_assignee": "Ward Water Inspector", "sla_days": 7, "sensitive": False, "identity_hiding": False, "default_priority": "LOW", "auto_resolution_allowed": True},
        # Electricity
        {"category_id": "CAT_07", "category": "Electricity Supply", "subcategory": "Transformer Sparks / Fire Hazard", "responsible_department_id": "DEPT_03", "default_assignee": "Sub-Divisional Officer MSEDCL", "sla_days": 1, "sensitive": False, "identity_hiding": False, "default_priority": "CRITICAL", "auto_resolution_allowed": False},
        {"category_id": "CAT_08", "category": "Electricity Supply", "subcategory": "Streetlight Not Working", "responsible_department_id": "DEPT_03", "default_assignee": "Streetlight Maintenance Officer", "sla_days": 5, "sensitive": False, "identity_hiding": False, "default_priority": "LOW", "auto_resolution_allowed": True},
        {"category_id": "CAT_09", "category": "Electricity Supply", "subcategory": "Frequent Unannounced Power Outage", "responsible_department_id": "DEPT_03", "default_assignee": "Feeder Incharge Engineer", "sla_days": 4, "sensitive": False, "identity_hiding": False, "default_priority": "MEDIUM", "auto_resolution_allowed": True},
        # Health
        {"category_id": "CAT_10", "category": "Public Health", "subcategory": "Doctor Absent at Primary Health Centre (PHC)", "responsible_department_id": "DEPT_04", "default_assignee": "District Health Officer", "sla_days": 3, "sensitive": False, "identity_hiding": False, "default_priority": "HIGH", "auto_resolution_allowed": False},
        {"category_id": "CAT_11", "category": "Public Health", "subcategory": "Shortage of Essential Medicines", "responsible_department_id": "DEPT_04", "default_assignee": "Civil Surgeon Medical Store", "sla_days": 5, "sensitive": False, "identity_hiding": False, "default_priority": "MEDIUM", "auto_resolution_allowed": False},
        # Sanitation
        {"category_id": "CAT_12", "category": "Sanitation & Waste", "subcategory": "Garbage Dump Overflowing on Street", "responsible_department_id": "DEPT_05", "default_assignee": "Sanitary Inspector", "sla_days": 2, "sensitive": False, "identity_hiding": False, "default_priority": "MEDIUM", "auto_resolution_allowed": True},
        {"category_id": "CAT_13", "category": "Sanitation & Waste", "subcategory": "Open Sewer / Overflowing Gutter", "responsible_department_id": "DEPT_05", "default_assignee": "Drainage Maintenance Incharge", "sla_days": 3, "sensitive": False, "identity_hiding": False, "default_priority": "HIGH", "auto_resolution_allowed": True},
        # Women & Child Safety (SENSITIVE)
        {"category_id": "CAT_14", "category": "Women & Child Safety", "subcategory": "Harassment of Girls near College/School", "responsible_department_id": "DEPT_06", "default_assignee": "WCD Women Safety Nodal", "sla_days": 1, "sensitive": True, "identity_hiding": True, "default_priority": "CRITICAL", "auto_resolution_allowed": False},
        {"category_id": "CAT_15", "category": "Women & Child Safety", "subcategory": "Child Labor at Commercial Establishment", "responsible_department_id": "DEPT_06", "default_assignee": "District Child Protection Officer", "sla_days": 2, "sensitive": True, "identity_hiding": True, "default_priority": "CRITICAL", "auto_resolution_allowed": False},
        {"category_id": "CAT_16", "category": "Women & Child Safety", "subcategory": "Domestic Violence / Abandonment", "responsible_department_id": "DEPT_06", "default_assignee": "Protection Officer WCD", "sla_days": 1, "sensitive": True, "identity_hiding": True, "default_priority": "CRITICAL", "auto_resolution_allowed": False},
        # Police Administration (SENSITIVE)
        {"category_id": "CAT_17", "category": "Police & Law", "subcategory": "Refusal to Register FIR / Police Inaction", "responsible_department_id": "DEPT_07", "default_assignee": "DySP Headquarters", "sla_days": 3, "sensitive": True, "identity_hiding": False, "default_priority": "HIGH", "auto_resolution_allowed": False},
        {"category_id": "CAT_18", "category": "Police & Law", "subcategory": "Illegal Gambling / Alcohol Den in Residential Area", "responsible_department_id": "DEPT_07", "default_assignee": "Local Crime Branch Inspector", "sla_days": 2, "sensitive": True, "identity_hiding": True, "default_priority": "HIGH", "auto_resolution_allowed": False},
        # Revenue & Land
        {"category_id": "CAT_19", "category": "Revenue Administration", "subcategory": "Delay in 7/12 Extract or Land Records", "responsible_department_id": "DEPT_08", "default_assignee": "Talathi / Tehsildar Office", "sla_days": 10, "sensitive": False, "identity_hiding": False, "default_priority": "LOW", "auto_resolution_allowed": True},
        {"category_id": "CAT_20", "category": "Revenue Administration", "subcategory": "Illegal Encroachment on Government Gairan Land", "responsible_department_id": "DEPT_08", "default_assignee": "Sub-Divisional Officer Revenue", "sla_days": 15, "sensitive": False, "identity_hiding": False, "default_priority": "MEDIUM", "auto_resolution_allowed": False},
        # Encroachment
        {"category_id": "CAT_21", "category": "Urban Encroachment", "subcategory": "Footpath Blocked by Commercial Stall", "responsible_department_id": "DEPT_09", "default_assignee": "Encroachment Removal Officer", "sla_days": 7, "sensitive": False, "identity_hiding": False, "default_priority": "MEDIUM", "auto_resolution_allowed": True},
        # Food & Civil Supplies
        {"category_id": "CAT_22", "category": "Food & Civil Supplies", "subcategory": "Ration Dealer Charging Extra Money / Denial", "responsible_department_id": "DEPT_10", "default_assignee": "District Supply Officer", "sla_days": 5, "sensitive": False, "identity_hiding": False, "default_priority": "HIGH", "auto_resolution_allowed": False},
        # Education
        {"category_id": "CAT_23", "category": "Education", "subcategory": "Poor Quality Mid-Day Meal in ZP School", "responsible_department_id": "DEPT_11", "default_assignee": "Block Education Officer", "sla_days": 3, "sensitive": False, "identity_hiding": False, "default_priority": "HIGH", "auto_resolution_allowed": False},
        # Social Welfare
        {"category_id": "CAT_24", "category": "Social Welfare", "subcategory": "Pending Old Age / Sanjay Gandhi Niradhar Pension", "responsible_department_id": "DEPT_12", "default_assignee": "Social Welfare Assistant Commissioner", "sla_days": 14, "sensitive": False, "identity_hiding": False, "default_priority": "MEDIUM", "auto_resolution_allowed": True},
        # Agriculture
        {"category_id": "CAT_25", "category": "Agriculture", "subcategory": "Bogus Seeds / Fertilizer Black Marketing", "responsible_department_id": "DEPT_13", "default_assignee": "District Quality Control Officer", "sla_days": 4, "sensitive": False, "identity_hiding": False, "default_priority": "HIGH", "auto_resolution_allowed": False},
        # Transport
        {"category_id": "CAT_26", "category": "Transport", "subcategory": "Overcharging Auto Rickshaw without Meter", "responsible_department_id": "DEPT_14", "default_assignee": "Assistant RTO Enforcement", "sla_days": 7, "sensitive": False, "identity_hiding": False, "default_priority": "LOW", "auto_resolution_allowed": True},
        # Anti-Corruption (SENSITIVE)
        {"category_id": "CAT_27", "category": "Anti-Corruption", "subcategory": "Bribe Demand by Government Official", "responsible_department_id": "DEPT_15", "default_assignee": "Superintendent of Police ACB", "sla_days": 2, "sensitive": True, "identity_hiding": True, "default_priority": "CRITICAL", "auto_resolution_allowed": False},
        # Stray Animals
        {"category_id": "CAT_28", "category": "Animal Control", "subcategory": "Aggressive Stray Dogs Biting Pedestrians", "responsible_department_id": "DEPT_16", "default_assignee": "Veterinary Medical Officer", "sla_days": 3, "sensitive": False, "identity_hiding": False, "default_priority": "HIGH", "auto_resolution_allowed": True},
        # Disaster / Fire
        {"category_id": "CAT_29", "category": "Disaster & Emergency", "subcategory": "Tree Fallen Blocking Main Highway", "responsible_department_id": "DEPT_17", "default_assignee": "Chief Fire Officer", "sla_days": 1, "sensitive": False, "identity_hiding": False, "default_priority": "CRITICAL", "auto_resolution_allowed": False},
        # Pollution
        {"category_id": "CAT_30", "category": "Environment & Pollution", "subcategory": "Illegal Burning of Plastic Waste", "responsible_department_id": "DEPT_18", "default_assignee": "Regional Environmental Officer", "sla_days": 5, "sensitive": False, "identity_hiding": False, "default_priority": "MEDIUM", "auto_resolution_allowed": True},
    ]

    with open(r'C:\Users\tanma\.gemini\antigravity\scratch\shikayat-hackfusion\prototype\data\grievance_category_master.csv', 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(categories[0].keys()))
        writer.writeheader()
        writer.writerows(categories)

    # 3. Mock Grievance History (800 records across Nanded talukas and localities)
    talukas = ["Nanded", "Biloli", "Deglur", "Kandhar", "Kinwat", "Loha", "Mahur", "Mudkhed", "Mukhed", "Hadgaon", "Bhokar"]
    localities = {
        "Nanded": ["Vazirabad", "Shivaji Nagar", "Taroda Naka", "CIDCO", "Worksheet Colony", "Old Mondha", "Anand Nagar", "Station Road"],
        "Biloli": ["Main Bazaar", "Kundan Bagh", "Station Galli", "Bazar Chowk"],
        "Deglur": ["Gandhi Chowk", "Nehru Nagar", "Somnathpur", "Bus Stand Road"],
        "Kandhar": ["Fort Road", "Shivaji Chowk", "Ganesh Nagar", "Bazar Galli"],
        "Kinwat": ["Forest Colony", "Subhash Chowk", "Adivasi Ashram Road"],
        "Loha": ["Malkhed Road", "Zilla Parishad Road", "Chowk Area"],
        "Mahur": ["Temple Road", "Dattatreya Colony", "Bypass Road"],
        "Mudkhed": ["Railway Colony", "Bazar Peth", "Weekly Market Ground"],
        "Mukhed": ["Rath Galli", "New Mondha", "Subhash Nagar"],
        "Hadgaon": ["Tahsil Road", "Civil Hospital Area", "Station Road"],
        "Bhokar": ["College Road", "Bazar Samiti", "Court Road"]
    }

    sample_texts = {
        "CAT_01": [
            ("English", "Huge potholes on the road near {} in {}, two-wheelers are slipping every evening."),
            ("Marathi", "{} येथील मुख्य रस्त्यावर खूप मोठे खड्डे पडले आहेत, दुचाकी घसरून अपघात होत आहेत."),
            ("Hindi", "{} के पास सड़क पर बहुत बड़े गड्ढे हैं, बारिश के बाद चलना मुश्किल हो गया है।"),
        ],
        "CAT_04": [
            ("English", "Tap water coming to our houses in {} is muddy and smells bad for the past 4 days."),
            ("Marathi", "{} भागामध्ये गेल्या ४ दिवसांपासून नळाला गढूळ आणि दुर्गंधीयुक्त पाणी येत आहे. आजारी पडण्याची भीती आहे."),
            ("Hindi", "{} में नल का पानी बहुत गंदा और बदबूदार आ रहा है, पीने लायक नहीं है।"),
        ],
        "CAT_08": [
            ("English", "Streetlights on the main lane of {} have not been functioning for over two weeks, making it pitch dark."),
            ("Marathi", "{} मधील मुख्य रस्त्यावरील पथदिवे गेल्या दोन आठवड्यांपासून बंद आहेत, रात्री चोरीची भीती वाटते."),
            ("Hindi", "{} के मुख्य रास्ते की स्ट्रीट लाइट दो हफ्तों से बंद है, पूरा अंधेरा रहता है।"),
        ],
        "CAT_12": [
            ("English", "Garbage collection truck hasn't visited {} for 6 days, trash bin is overflowing onto the street."),
            ("Marathi", "{} येथील कचरा कुंडी पूर्ण भरून रस्त्यावर कचरा पसरला आहे, दुर्गंधी सुटली आहे."),
            ("Hindi", "{} में कचरे का ढेर लगा है और 6 दिनों से गाड़ी नहीं आई है।"),
        ],
        "CAT_14": [
            ("English", "Group of boys harassing school girls near bus stop in {}, please take immediate strict action."),
            ("Marathi", "{} येथील बस थांब्याजवळ मुलींची छेड काढली जात आहे, त्वरित पोलीस गस्त सुरू करा."),
            ("Hindi", "{} में स्कूल की बच्चियों को कुछ लड़के परेशान करते हैं, सुरक्षा की सख्त जरूरत है।"),
        ],
        "CAT_27": [
            ("English", "Officer at tehsil counter in {} is demanding 2000 rupees bribe to issue income certificate."),
            ("Marathi", "{} तहसील कार्यालयातील कर्मचारी उत्पन्नाच्या दाखल्यासाठी २ हजार रुपयांची लाच मागत आहे."),
            ("Hindi", "{} तहसील में बिना रिश्वत दिए काम नहीं किया जा रहा, 2000 रुपये मांग रहे हैं।"),
        ]
    }

    # Generate 800 rows
    history_records = []
    base_date = datetime(2026, 1, 1)

    for i in range(1, 801):
        gid = f"GRV_{i:04d}"
        cat = random.choice(categories)
        cid = cat["category_id"]
        c_name = cat["category"]
        c_sub = cat["subcategory"]
        dept_id = cat["responsible_department_id"]
        taluka = random.choice(talukas)
        locality = random.choice(localities.get(taluka, ["Main Market"]))

        # Text selection
        if cid in sample_texts:
            lang, template = random.choice(sample_texts[cid])
            complaint_text = template.format(locality, taluka) if "{}" in template else template
        else:
            complaint_text = f"Severe issue reported regarding {c_sub} at {locality}, {taluka}. Requires urgent intervention."

        sub_delta = random.randint(0, 300)
        sub_date = base_date + timedelta(days=sub_delta)
        sla_d = cat["sla_days"]
        res_days = random.randint(1, sla_d + 4)
        res_date = sub_date + timedelta(days=res_days)

        is_auto_closed = cat["auto_resolution_allowed"] and random.random() > 0.4 and not cat["sensitive"]
        status = "RESOLVED" if res_date < datetime(2026, 11, 1) else random.choice(["OPEN", "IN_PROGRESS", "RESOLVED"])
        
        if status == "RESOLVED":
            res_text = f"Action taken by {cat['default_assignee']}. Issue inspected and resolved at {locality}."
            feedback = random.choice(["Satisfied with prompt action", "Good work", "Resolved on time", "Took too long", "Average response"])
            actor = "AI_SYSTEM" if is_auto_closed else "NODAL_OFFICER"
        else:
            res_date = ""
            res_text = ""
            feedback = ""
            actor = ""
            is_auto_closed = False

        history_records.append({
            "grievance_id": gid,
            "complaint_text": complaint_text,
            "category_id": cid,
            "category": c_name,
            "subcategory": c_sub,
            "department_id": dept_id,
            "broad_location_taluka": taluka,
            "broad_location_locality": locality,
            "submission_date": sub_date.strftime("%Y-%m-%d"),
            "resolution_date": res_date.strftime("%Y-%m-%d") if isinstance(res_date, datetime) else "",
            "status": status,
            "resolution_text": res_text,
            "citizen_feedback": feedback,
            "priority": cat["default_priority"],
            "sla_days": sla_d,
            "sensitive": cat["sensitive"],
            "identity_hiding": cat["identity_hiding"],
            "resolution_actor": actor,
            "ai_auto_closed": is_auto_closed
        })

    with open(r'C:\Users\tanma\.gemini\antigravity\scratch\shikayat-hackfusion\prototype\data\mock_grievance_history.csv', 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(history_records[0].keys()))
        writer.writeheader()
        writer.writerows(history_records)

    print(f"Generated 20 departments, 30 categories, and {len(history_records)} history records successfully.")

if __name__ == "__main__":
    generate_data()
