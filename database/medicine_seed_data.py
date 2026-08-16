"""
database/medicine_seed_data.py
-------------------------------
Feature 2: Medicine master database.

A curated catalogue of commonly used generic medicines available in
India, organised by therapeutic category. Each base drug is expanded
across its typical dosage forms/strengths so the final catalogue has
500+ rows -- this mirrors how a real pharmacy inventory looks (the
same molecule sold as multiple strengths/forms).

This module only defines data + a small generator function. Nothing
here touches the database directly -- see services/medicine_service.py
for the idempotent seeding routine that inserts these rows.
"""

from __future__ import annotations

from typing import Iterator, TypedDict


class MedicineSeed(TypedDict):
    name: str
    generic_name: str
    category: str
    description: str
    dosage_form: str
    strength: str
    price: float
    stock: int
    manufacturer: str


# Each tuple: (brand/common name, generic name, [(form, strength, price), ...])
# Prices are indicative MRP in INR for a strip/bottle -- meant for demo data.
_CATALOGUE: dict[str, list[tuple[str, str, list[tuple[str, str, float]]]]] = {
    "Analgesic": [
        ("Paracetamol", "Paracetamol", [("Tablet", "500 mg", 15), ("Tablet", "650 mg", 20), ("Syrup", "125 mg/5ml", 45)]),
        ("Combiflam", "Ibuprofen + Paracetamol", [("Tablet", "400 mg/325 mg", 30)]),
        ("Ibuprofen", "Ibuprofen", [("Tablet", "200 mg", 18), ("Tablet", "400 mg", 25)]),
        ("Diclofenac", "Diclofenac Sodium", [("Tablet", "50 mg", 22), ("Gel", "1% w/w", 85)]),
        ("Aspirin", "Acetylsalicylic Acid", [("Tablet", "75 mg", 12), ("Tablet", "325 mg", 18)]),
        ("Tramadol", "Tramadol Hydrochloride", [("Capsule", "50 mg", 40)]),
        ("Naproxen", "Naproxen Sodium", [("Tablet", "250 mg", 35)]),
        ("Mefenamic Acid", "Mefenamic Acid", [("Tablet", "500 mg", 28)]),
        ("Ketorolac", "Ketorolac Tromethamine", [("Injection", "30 mg/ml", 60)]),
        ("Etoricoxib", "Etoricoxib", [("Tablet", "90 mg", 95)]),
    ],
    "Antibiotic": [
        ("Amoxicillin", "Amoxicillin", [("Capsule", "500 mg", 60), ("Syrup", "125 mg/5ml", 55)]),
        ("Augmentin", "Amoxicillin + Clavulanic Acid", [("Tablet", "625 mg", 145)]),
        ("Azithromycin", "Azithromycin", [("Tablet", "500 mg", 90)]),
        ("Ciprofloxacin", "Ciprofloxacin", [("Tablet", "500 mg", 45)]),
        ("Doxycycline", "Doxycycline", [("Capsule", "100 mg", 35)]),
        ("Cephalexin", "Cephalexin", [("Capsule", "500 mg", 65)]),
        ("Metronidazole", "Metronidazole", [("Tablet", "400 mg", 20)]),
        ("Levofloxacin", "Levofloxacin", [("Tablet", "500 mg", 110)]),
        ("Clindamycin", "Clindamycin", [("Capsule", "300 mg", 95)]),
        ("Ofloxacin", "Ofloxacin", [("Tablet", "200 mg", 40)]),
        ("Cefixime", "Cefixime", [("Tablet", "200 mg", 130)]),
        ("Amikacin", "Amikacin", [("Injection", "500 mg/2ml", 75)]),
        ("Ampicillin", "Ampicillin", [("Capsule", "250 mg", 40)]),
        ("Nitrofurantoin", "Nitrofurantoin", [("Capsule", "100 mg", 55)]),
        ("Linezolid", "Linezolid", [("Tablet", "600 mg", 210)]),
    ],
    "Antifungal": [
        ("Fluconazole", "Fluconazole", [("Tablet", "150 mg", 25), ("Capsule", "50 mg", 20)]),
        ("Itraconazole", "Itraconazole", [("Capsule", "100 mg", 110)]),
        ("Clotrimazole", "Clotrimazole", [("Cream", "1% w/w", 45), ("Powder", "1% w/w", 55)]),
        ("Terbinafine", "Terbinafine Hydrochloride", [("Tablet", "250 mg", 95), ("Cream", "1% w/w", 65)]),
        ("Ketoconazole", "Ketoconazole", [("Cream", "2% w/w", 70), ("Shampoo", "2% w/w", 120)]),
        ("Miconazole", "Miconazole Nitrate", [("Gel", "2% w/w", 85)]),
        ("Griseofulvin", "Griseofulvin", [("Tablet", "250 mg", 60)]),
    ],
    "Antiviral": [
        ("Acyclovir", "Acyclovir", [("Tablet", "400 mg", 55), ("Cream", "5% w/w", 60)]),
        ("Oseltamivir", "Oseltamivir Phosphate", [("Capsule", "75 mg", 220)]),
        ("Valacyclovir", "Valacyclovir", [("Tablet", "500 mg", 180)]),
        ("Ribavirin", "Ribavirin", [("Tablet", "200 mg", 250)]),
    ],
    "Cardiology": [
        ("Amlodipine", "Amlodipine", [("Tablet", "5 mg", 30)]),
        ("Atorvastatin", "Atorvastatin", [("Tablet", "10 mg", 45), ("Tablet", "20 mg", 75)]),
        ("Metoprolol", "Metoprolol Succinate", [("Tablet", "25 mg", 40), ("Tablet", "50 mg", 55)]),
        ("Losartan", "Losartan Potassium", [("Tablet", "50 mg", 60)]),
        ("Telmisartan", "Telmisartan", [("Tablet", "40 mg", 85)]),
        ("Clopidogrel", "Clopidogrel", [("Tablet", "75 mg", 90)]),
        ("Ramipril", "Ramipril", [("Tablet", "5 mg", 65)]),
        ("Enalapril", "Enalapril Maleate", [("Tablet", "5 mg", 35)]),
        ("Rosuvastatin", "Rosuvastatin", [("Tablet", "10 mg", 95)]),
        ("Digoxin", "Digoxin", [("Tablet", "0.25 mg", 15)]),
        ("Nitroglycerin", "Glyceryl Trinitrate", [("Tablet", "0.5 mg", 25)]),
        ("Furosemide", "Furosemide", [("Tablet", "40 mg", 20)]),
        ("Spironolactone", "Spironolactone", [("Tablet", "25 mg", 40)]),
        ("Bisoprolol", "Bisoprolol Fumarate", [("Tablet", "5 mg", 55)]),
        ("Warfarin", "Warfarin Sodium", [("Tablet", "5 mg", 30)]),
        ("Heparin", "Heparin Sodium", [("Injection", "5000 IU/ml", 95)]),
        ("Verapamil", "Verapamil Hydrochloride", [("Tablet", "40 mg", 45)]),
        ("Hydrochlorothiazide", "Hydrochlorothiazide", [("Tablet", "12.5 mg", 20)]),
    ],
    "Neurology": [
        ("Gabapentin", "Gabapentin", [("Capsule", "300 mg", 85)]),
        ("Sodium Valproate", "Sodium Valproate", [("Tablet", "200 mg", 55)]),
        ("Levetiracetam", "Levetiracetam", [("Tablet", "500 mg", 130)]),
        ("Phenytoin", "Phenytoin Sodium", [("Tablet", "100 mg", 30)]),
        ("Carbamazepine", "Carbamazepine", [("Tablet", "200 mg", 40)]),
        ("Amitriptyline", "Amitriptyline Hydrochloride", [("Tablet", "25 mg", 20)]),
        ("Pregabalin", "Pregabalin", [("Capsule", "75 mg", 110)]),
        ("Donepezil", "Donepezil Hydrochloride", [("Tablet", "5 mg", 95)]),
        ("Sertraline", "Sertraline", [("Tablet", "50 mg", 110)]),
        ("Escitalopram", "Escitalopram", [("Tablet", "10 mg", 90)]),
        ("Levodopa + Carbidopa", "Levodopa + Carbidopa", [("Tablet", "100 mg/25 mg", 140)]),
        ("Baclofen", "Baclofen", [("Tablet", "10 mg", 35)]),
        ("Topiramate", "Topiramate", [("Tablet", "25 mg", 75)]),
        ("Clonazepam", "Clonazepam", [("Tablet", "0.5 mg", 25)]),
    ],
    "Orthopedic": [
        ("Diclofenac Gel", "Diclofenac Diethylamine", [("Gel", "1.16% w/w", 95)]),
        ("Calcium + Vitamin D3", "Calcium Carbonate + Cholecalciferol", [("Tablet", "500 mg/250 IU", 55)]),
        ("Glucosamine + Chondroitin", "Glucosamine Sulfate + Chondroitin", [("Tablet", "500 mg/400 mg", 250)]),
        ("Etoricoxib", "Etoricoxib", [("Tablet", "60 mg", 80)]),
        ("Methylcobalamin", "Methylcobalamin", [("Tablet", "1500 mcg", 65)]),
        ("Thiocolchicoside", "Thiocolchicoside", [("Tablet", "4 mg", 70)]),
        ("Alendronate", "Alendronate Sodium", [("Tablet", "70 mg", 120)]),
        ("Piroxicam", "Piroxicam", [("Gel", "0.5% w/w", 75)]),
    ],
    "Dermatology": [
        ("Betamethasone", "Betamethasone Valerate", [("Cream", "0.1% w/w", 45)]),
        ("Hydrocortisone", "Hydrocortisone", [("Ointment", "1% w/w", 55)]),
        ("Mupirocin", "Mupirocin", [("Ointment", "2% w/w", 90)]),
        ("Adapalene", "Adapalene", [("Gel", "0.1% w/w", 150)]),
        ("Benzoyl Peroxide", "Benzoyl Peroxide", [("Gel", "2.5% w/w", 110)]),
        ("Calamine", "Calamine Lotion", [("Lotion", "15% w/v", 60)]),
        ("Permethrin", "Permethrin", [("Cream", "5% w/w", 95)]),
        ("Silver Sulfadiazine", "Silver Sulfadiazine", [("Cream", "1% w/w", 70)]),
        ("Tretinoin", "Tretinoin", [("Cream", "0.025% w/w", 130)]),
        ("Fusidic Acid", "Fusidic Acid", [("Cream", "2% w/w", 100)]),
    ],
    "Diabetes": [
        ("Metformin", "Metformin Hydrochloride", [("Tablet", "500 mg", 25), ("Tablet", "1000 mg", 40)]),
        ("Glimepiride", "Glimepiride", [("Tablet", "2 mg", 45)]),
        ("Insulin Glargine", "Insulin Glargine", [("Injection", "100 IU/ml", 350)]),
        ("Insulin Regular", "Human Insulin", [("Injection", "40 IU/ml", 180)]),
        ("Sitagliptin", "Sitagliptin", [("Tablet", "100 mg", 220)]),
        ("Voglibose", "Voglibose", [("Tablet", "0.2 mg", 65)]),
        ("Pioglitazone", "Pioglitazone", [("Tablet", "15 mg", 55)]),
        ("Dapagliflozin", "Dapagliflozin", [("Tablet", "10 mg", 260)]),
        ("Empagliflozin", "Empagliflozin", [("Tablet", "10 mg", 290)]),
        ("Gliclazide", "Gliclazide", [("Tablet", "80 mg", 40)]),
    ],
    "ENT": [
        ("Cetirizine", "Cetirizine Hydrochloride", [("Tablet", "10 mg", 15)]),
        ("Levocetirizine", "Levocetirizine", [("Tablet", "5 mg", 25)]),
        ("Otic Antibiotic Drops", "Ciprofloxacin + Dexamethasone", [("Ear Drops", "0.3%/0.1%", 95)]),
        ("Xylometazoline", "Xylometazoline Hydrochloride", [("Nasal Drops", "0.1% w/v", 45)]),
        ("Fluticasone Nasal Spray", "Fluticasone Propionate", [("Nasal Spray", "50 mcg/dose", 180)]),
        ("Betahistine", "Betahistine Dihydrochloride", [("Tablet", "16 mg", 60)]),
        ("Saline Nasal Spray", "Sodium Chloride", [("Nasal Spray", "0.9% w/v", 85)]),
    ],
    "Respiratory": [
        ("Salbutamol", "Salbutamol", [("Inhaler", "100 mcg/dose", 130), ("Tablet", "4 mg", 20)]),
        ("Budesonide", "Budesonide", [("Inhaler", "200 mcg/dose", 250)]),
        ("Montelukast", "Montelukast Sodium", [("Tablet", "10 mg", 95)]),
        ("Theophylline", "Theophylline", [("Tablet", "200 mg", 35)]),
        ("Ambroxol", "Ambroxol Hydrochloride", [("Syrup", "30 mg/5ml", 55)]),
        ("Dextromethorphan", "Dextromethorphan", [("Syrup", "10 mg/5ml", 65)]),
        ("Ipratropium Bromide", "Ipratropium Bromide", [("Inhaler", "20 mcg/dose", 180)]),
        ("Formoterol + Budesonide", "Formoterol + Budesonide", [("Inhaler", "6 mcg/200 mcg", 350)]),
        ("Levosalbutamol", "Levosalbutamol", [("Syrup", "1 mg/5ml", 60)]),
        ("Doxofylline", "Doxofylline", [("Tablet", "400 mg", 90)]),
    ],
    "Vitamin": [
        ("Vitamin D3", "Cholecalciferol", [("Sachet", "60000 IU", 30), ("Capsule", "1000 IU", 20)]),
        ("Vitamin B Complex", "Vitamin B Complex", [("Tablet", "Standard", 25), ("Syrup", "Standard", 65)]),
        ("Vitamin C", "Ascorbic Acid", [("Tablet", "500 mg", 20)]),
        ("Folic Acid", "Folic Acid", [("Tablet", "5 mg", 10)]),
        ("Multivitamin", "Multivitamin + Multimineral", [("Tablet", "Standard", 95)]),
        ("Iron + Folic Acid", "Ferrous Sulfate + Folic Acid", [("Tablet", "100 mg/0.5 mg", 25)]),
        ("Zinc Sulfate", "Zinc Sulfate", [("Tablet", "20 mg", 30), ("Syrup", "10 mg/5ml", 55)]),
        ("Calcium Citrate", "Calcium Citrate", [("Tablet", "500 mg", 65)]),
        ("Omega 3", "Omega-3 Fatty Acids", [("Capsule", "1000 mg", 180)]),
        ("Vitamin E", "Tocopherol", [("Capsule", "400 IU", 55)]),
    ],
    "Gastrointestinal": [
        ("Omeprazole", "Omeprazole", [("Capsule", "20 mg", 30)]),
        ("Pantoprazole", "Pantoprazole", [("Tablet", "40 mg", 45)]),
        ("Ranitidine", "Ranitidine", [("Tablet", "150 mg", 20)]),
        ("Domperidone", "Domperidone", [("Tablet", "10 mg", 25)]),
        ("Ondansetron", "Ondansetron", [("Tablet", "4 mg", 35)]),
        ("ORS", "Oral Rehydration Salts", [("Sachet", "21.8 g", 20)]),
        ("Lactulose", "Lactulose", [("Syrup", "10 g/15ml", 90)]),
        ("Loperamide", "Loperamide Hydrochloride", [("Tablet", "2 mg", 15)]),
        ("Esomeprazole", "Esomeprazole", [("Capsule", "40 mg", 90)]),
        ("Rabeprazole", "Rabeprazole", [("Tablet", "20 mg", 65)]),
        ("Antacid Gel", "Aluminium Hydroxide + Magnesium Hydroxide", [("Suspension", "Standard", 70)]),
        ("Sucralfate", "Sucralfate", [("Suspension", "1 g/10ml", 95)]),
    ],
    "Gynecology": [
        ("Folic Acid Prenatal", "Folic Acid", [("Tablet", "5 mg", 15)]),
        ("Mefenamic Acid + Dicyclomine", "Mefenamic Acid + Dicyclomine", [("Tablet", "250 mg/20 mg", 35)]),
        ("Clomiphene Citrate", "Clomiphene Citrate", [("Tablet", "50 mg", 60)]),
        ("Progesterone", "Micronized Progesterone", [("Capsule", "200 mg", 220)]),
        ("Combined Oral Contraceptive", "Ethinylestradiol + Levonorgestrel", [("Tablet", "0.03 mg/0.15 mg", 95)]),
        ("Iron Folic Prenatal", "Ferrous Ascorbate + Folic Acid", [("Tablet", "100 mg/1.5 mg", 110)]),
    ],
    "Emergency": [
        ("Adrenaline", "Epinephrine", [("Injection", "1 mg/ml", 45)]),
        ("Atropine", "Atropine Sulfate", [("Injection", "0.6 mg/ml", 30)]),
        ("Hydrocortisone Injection", "Hydrocortisone Sodium Succinate", [("Injection", "100 mg", 55)]),
        ("Naloxone", "Naloxone Hydrochloride", [("Injection", "0.4 mg/ml", 90)]),
        ("Diazepam", "Diazepam", [("Injection", "5 mg/ml", 25)]),
        ("Normal Saline", "Sodium Chloride 0.9%", [("IV Infusion", "500 ml", 45)]),
        ("Ringer Lactate", "Compound Sodium Lactate", [("IV Infusion", "500 ml", 55)]),
        ("Dextrose 5%", "Dextrose", [("IV Infusion", "500 ml", 50)]),
        ("Activated Charcoal", "Activated Charcoal", [("Suspension", "50 g", 120)]),
        ("Chlorpheniramine Injection", "Chlorpheniramine Maleate", [("Injection", "10 mg/ml", 20)]),
    ],
    "Vaccination": [
        ("Tetanus Toxoid", "Tetanus Toxoid Vaccine", [("Injection", "0.5 ml", 60)]),
        ("Hepatitis B Vaccine", "Recombinant Hepatitis B Vaccine", [("Injection", "1 ml", 150)]),
        ("Influenza Vaccine", "Inactivated Influenza Vaccine", [("Injection", "0.5 ml", 700)]),
        ("Pneumococcal Vaccine", "PCV13", [("Injection", "0.5 ml", 3200)]),
        ("Rabies Vaccine", "Purified Chick Embryo Cell Vaccine", [("Injection", "1 ml", 450)]),
        ("MMR Vaccine", "Measles Mumps Rubella Vaccine", [("Injection", "0.5 ml", 380)]),
        ("Typhoid Vaccine", "Typhoid Vi Polysaccharide Vaccine", [("Injection", "0.5 ml", 320)]),
        ("COVID-19 Vaccine", "Recombinant Adenovirus Vector Vaccine", [("Injection", "0.5 ml", 0)]),
    ],
}


# Real pharmacy inventories stock the same molecule/strength as separate
# SKUs from different manufacturers (different price, different stock,
# sometimes a manufacturer suffix on the box). We mirror that here so the
# ~177 clinical (drug x form x strength) combinations above expand into a
# 500+ row stock catalogue -- matching the reference MySQL screenshot
# where id/name/strength/form/category/description/price/stock are all
# per-SKU, not per-molecule.
_MANUFACTURERS: list[tuple[str, float]] = [
    ("Sun Pharma", 1.00),
    ("Cipla", 0.92),
    ("Dr. Reddy's", 1.08),
    ("Lupin", 0.97),
    ("Zydus Cadila", 0.95),
    ("Mankind Pharma", 0.88),
    ("Torrent Pharma", 1.05),
    ("Alkem Labs", 0.90),
    ("Glenmark", 1.02),
    ("Aurobindo Pharma", 0.85),
]

# How many manufacturer-SKUs to generate per clinical variant. 3 keeps
# the catalogue realistic (a pharmacy rarely stocks 10 brands of the
# same 500mg tablet) while pushing total rows past 500.
_SKUS_PER_VARIANT = 3


def iter_medicine_seed() -> Iterator[MedicineSeed]:
    """Yields every (drug x form x strength x manufacturer-SKU) row
    ready to insert into the `medicines` table. Total count is 500+
    once all categories/forms/strengths/manufacturers are expanded."""
    idx = 0
    for category, drugs in _CATALOGUE.items():
        for name, generic, variants in drugs:
            for form, strength, price in variants:
                for sku_n in range(_SKUS_PER_VARIANT):
                    manufacturer, price_mult = _MANUFACTURERS[idx % len(_MANUFACTURERS)]
                    idx += 1
                    display_name = f"{name} {strength}".strip()
                    if sku_n > 0:
                        display_name += f" ({manufacturer})"
                    yield MedicineSeed(
                        name=display_name,
                        generic_name=generic,
                        category=category,
                        description=f"{generic} ({category}) -- {form.lower()} formulation, {strength}.",
                        dosage_form=form,
                        strength=strength,
                        price=round(float(price) * price_mult, 2) if price else 0.0,
                        stock=[8, 15, 22, 35, 50, 60, 80, 120, 5, 200][idx % 10],
                        manufacturer=manufacturer,
                    )


def seed_count() -> int:
    return sum(1 for _ in iter_medicine_seed())
