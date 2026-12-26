"""Données fictives et modèles de documents (français, anglais, arabe) pour le jeu de test.

Tout est inventé : aucun vrai document ni aucune vraie personne. Les documents arabes mêlent des libellés arabes
et des identifiants latins (VIN, noms, numéros), ce qui est le cas courant des documents bilingues.
"""

FIRST_NAMES = ["Amadou", "Fatoumata", "Moussa", "Aminata", "Ibrahima", "Mariam", "Oumar", "Kadiatou", "Seydou",
               "Awa", "Boubacar", "Rokia", "Sekou", "Djénéba", "Mamadou", "Salimata", "Adama", "Assétou"]
LAST_NAMES = ["Traoré", "Diallo", "Keïta", "Coulibaly", "Sangaré", "Dembélé", "Konaté", "Touré", "Diarra",
              "Sidibé", "Camara", "Cissé", "Doumbia", "Maïga"]
VEHICLES = [("Toyota", "Corolla"), ("Toyota", "Hilux"), ("Peugeot", "208"), ("Renault", "Duster"),
            ("Hyundai", "Tucson"), ("Nissan", "Qashqai"), ("Kia", "Sportage"), ("Suzuki", "Swift")]
SELLERS = ["Sahel Auto SARL", "Niger Motors", "Bamako Automobiles", "Mali Cars Import"]
PLACES = ["Bamako", "Ségou", "Sikasso", "Kayes", "Mopti", "Koulikoro"]
VIN_ALPHABET = "ABCDEFGHJKLMNPRSTUVWXYZ0123456789"   # un VIN n'utilise ni I, ni O, ni Q

# Champs attendus (donc évalués) par type de document
EXPECTED_FIELDS = {
    "ID_DOCUMENT": ["owner_name", "id_number", "date"],
    "PROOF_OF_OWNERSHIP": ["owner_name", "vin", "reference", "amount", "date"],
    "TECHNICAL_DOCUMENT": ["brand", "model", "manufacture_year", "vin"],
    "CUSTOMS_DOCUMENT": ["vin", "date"],
}

TEMPLATES = {
    "ID_DOCUMENT": {
        "fr": ["RÉPUBLIQUE DU MALI", "CARTE NATIONALE D'IDENTITÉ", "Nom et prénoms: {first} {last}",
               "Date de naissance: {dob}", "Lieu de naissance: {place}", "NINA: {nina}"],
        "en": ["REPUBLIC OF MALI", "NATIONAL IDENTITY CARD", "Full name: {first} {last}",
               "Date of birth: {dob}", "Place of birth: {place}", "NINA: {nina}"],
        "ar": ["جمهورية مالي", "بطاقة التعريف الوطنية", "الاسم الكامل: {first} {last}",
               "تاريخ الميلاد: {dob}", "NINA: {nina}"],
    },
    "PROOF_OF_OWNERSHIP": {
        "fr": ["FACTURE No {ref}", "Acheteur: {first} {last}", "Vendeur: {seller}", "Véhicule: {brand} {model}",
               "VIN: {vin}", "Montant: {amount} FCFA", "Date: {date}"],
        "en": ["INVOICE No {ref}", "Buyer: {first} {last}", "Seller: {seller}", "Vehicle: {brand} {model}",
               "VIN: {vin}", "Amount: {amount} XOF", "Date: {date}"],
        "ar": ["فاتورة رقم {ref}", "المشتري: {first} {last}", "البائع: {seller}", "المركبة: {brand} {model}",
               "VIN: {vin}", "المبلغ: {amount} FCFA", "التاريخ: {date}"],
    },
    "TECHNICAL_DOCUMENT": {
        "fr": ["FICHE TECHNIQUE DU VÉHICULE", "Marque: {brand}", "Modèle: {model}", "Année de fabrication: {year}",
               "Numéro de châssis (VIN): {vin}", "Puissance: {kw} kW", "Cylindrée: {cc} cm3"],
        "en": ["VEHICLE TECHNICAL SHEET", "Make: {brand}", "Model: {model}", "Year of manufacture: {year}",
               "Chassis number (VIN): {vin}", "Power: {kw} kW", "Engine capacity: {cc} cm3"],
        "ar": ["شهادة المطابقة", "الماركة: {brand}", "الطراز: {model}", "سنة الصنع: {year}",
               "رقم الهيكل (VIN): {vin}", "محرك: {cc} cm3"],
    },
    "CUSTOMS_DOCUMENT": {
        "fr": ["DÉCLARATION EN DOUANE", "Bureau des douanes de {place}", "VIN: {vin}", "Date: {date}"],
        "en": ["CUSTOMS DECLARATION", "Customs office of {place}", "VIN: {vin}", "Date: {date}"],
        "ar": ["تصريح جمركي", "مكتب الجمارك في {place}", "VIN: {vin}", "التاريخ: {date}"],
    },
}
