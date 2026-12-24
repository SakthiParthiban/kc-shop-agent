"""
replies.py - fixed replies for button taps and photo search (no AI call, no cost).
Other languages fall through to the AI.
"""

LANGUAGES = {
    "en": "English", "ta": "Tamil (Tamil script)", "tanglish": "Thanglish (Tamil in English letters)",
    "hi": "Hindi", "te": "Telugu", "ml": "Malayalam",
}

QUICK = {
    "en": {
        "offers": "These offers are running now. Anything catch your eye?",
        "no_offers": "No offers running just now. Tell me your budget and I’ll find some nice sarees for you?",
        "collections": "Take a look at our collections. Tap whichever you like.",
        "stores": "Here are our showrooms. Tap for directions or to call.",
        "shipping": "Free shipping across India on orders above ₹1,000, and we ship worldwide. "
                    "COD is available below ₹5,000 (not for customised orders). "
                    "Exchange within 7 days with bill and tag.",
        "video": "Sure! Please share your name and phone number for a Video Call Shopping callback. "
                 "We use the number only for this call.",
        "chips": ["Offers & Deals", "Silk sarees under ₹1500", "Showroom details"],
    },
    "ta": {
        "offers": "தற்போதைய சலுகைகள் இதோ. உங்களுக்கு எது பிடித்திருக்கிறது?",
        "no_offers": "இப்போது சலுகைகள் எதுவும் இல்லை. உங்கள் பட்ஜெட்டில் சேலைகள் காட்டவா?",
        "collections": "எங்கள் கலெக்ஷன்கள் இதோ. பார்க்க ஒன்றைத் தொடுங்கள்.",
        "stores": "எங்கள் ஷோரூம்கள் இதோ. வழி பார்க்க அல்லது அழைக்கத் தொடுங்கள்.",
        "shipping": "₹1,000-க்கு மேல் ஆர்டருக்கு இந்தியா முழுவதும் இலவச டெலிவரி; வெளிநாட்டுக்கும் அனுப்புகிறோம். "
                    "₹5,000-க்கு கீழ் COD உண்டு (கஸ்டமைஸ் ஆர்டருக்கு இல்லை). "
                    "பில் மற்றும் டேக் உடன் 7 நாட்களுக்குள் எக்ஸ்சேஞ்ச் செய்யலாம்.",
        "video": "சரி! வீடியோ கால் ஷாப்பிங்கிற்கு உங்கள் பெயர் மற்றும் போன் நம்பரைச் சொல்லுங்கள். "
                 "இந்த அழைப்புக்கு மட்டுமே நம்பரைப் பயன்படுத்துவோம்.",
        "chips": ["சலுகைகள்", "₹1500-க்குள் பட்டு சேலை", "ஷோரூம் விவரம்"],
    },
    "tanglish": {
        "offers": "Ippo indha offers poitu irukku. Edhu pudichirukku nu sollunga.",
        "no_offers": "Ippo offer edhuvum illa. Unga budget sollunga, nalla sarees eduthu kaatattuma?",
        "collections": "Namma collections ellaam idhula irukku. Pudichadha tap panni paarunga.",
        "stores": "Namma showrooms idho. Directions illa call-ku tap pannunga.",
        "shipping": "₹1,000-ku mela order-ku India full-ah free shipping; worldwide-um anupparom. "
                    "₹5,000-ku keezha COD irukku (customised order-ku illa). "
                    "Bill and tag-oda 7 days-kulla exchange pannalaam.",
        "video": "Kandippa! Video Call Shopping-ku unga peyar and phone number sollunga. "
                 "Indha call-ku mattum dhaan number use pannuvom.",
        "chips": ["Offers", "1500 kulla silk saree", "Showroom details"],
    },
}

TRACK = {
    "en": "Sure, let me check your order. Please enter your order number and the last 4 digits "
          "of the phone number on the order. These are used only to find your order.",
    "ta": "சரி, உங்கள் ஆர்டரைப் பார்க்கிறேன். ஆர்டர் எண்ணையும், ஆர்டரில் உள்ள போன் நம்பரின் "
          "கடைசி 4 இலக்கங்களையும் கொடுங்கள். இவை உங்கள் ஆர்டரைக் கண்டுபிடிக்க மட்டுமே பயன்படும்.",
    "tanglish": "Sure, order-ah paakalaam. Order number-um, order-la kudutha phone number-oda last 4 "
                "digits-um kudunga. Idhu unga order-ah kandupidikka mattum dhaan.",
}

# Shown when a limit is reached. Plain 200 replies (never a 429). The WhatsApp link
# turns into an "Open WhatsApp" button in the chat, so no frontend change is needed.
WHATSAPP_URL = "https://wa.me/916384111286"
LIMITED = {
    "user": {  # this customer / this network sent too many messages
        "en": "You have sent many messages in a short time. Please wait a little and try again, "
              f"or reach our team on WhatsApp: {WHATSAPP_URL}",
        "ta": "குறுகிய நேரத்தில் அதிக செய்திகள் அனுப்பப்பட்டுள்ளன. சிறிது நேரம் கழித்து முயற்சிக்கவும், "
              f"அல்லது எங்கள் குழுவை WhatsApp-ல் தொடர்பு கொள்ளவும்: {WHATSAPP_URL}",
        "tanglish": "Konja neratthula neraya messages anuppiteenga. Konjam wait panni try pannunga, "
                    f"illa engal team-ah WhatsApp-la contact pannunga: {WHATSAPP_URL}",
    },
    "busy": {  # hourly / daily cap for all customers together
        "en": "Our AI assistant is busy right now. You can book a Video Call Shopping slot and leave "
              f"your phone number, or reach our team directly on WhatsApp: {WHATSAPP_URL}",
        "ta": "எங்கள் AI உதவியாளர் இப்போது பிஸியாக உள்ளார். Video Call Shopping மூலம் உங்கள் போன் நம்பரை "
              f"விட்டுச் செல்லுங்கள், அல்லது WhatsApp-ல் எங்கள் குழுவை நேரடியாகத் தொடர்பு கொள்ளுங்கள்: {WHATSAPP_URL}",
        "tanglish": "Namma AI assistant ippo konjam busy-ah irukku. Video Call Shopping-la unga phone number-ah "
                    f"vittuttu pongga, illa direct-ah WhatsApp pannunga: {WHATSAPP_URL}",
    },
}
# Chips that never need the AI: the first opens the video-call page, the second is answered without AI.
LIMITED_CHIPS = ["Video Call Shopping", "Offers & Deals"]

PHOTO = {
    "ta": {"exact": "கிடைத்துவிட்டது! இதே மாதிரி பொருட்கள் இதோ.",
           "similar": "அதே பொருள் கிடைக்கவில்லை; ஸ்டாக்கில் உள்ள நெருங்கிய மாடல்கள் இதோ.",
           "none": "இதற்குப் பொருத்தமானது கிடைக்கவில்லை. வீடியோ காலில் எங்கள் குழு பார்த்துச் சொல்லும்."},
    "tanglish": {"exact": "Kedaichiruchu! Idhe collection-la irukkaradhu idho.",
                 "similar": "Adhe piece kedaikkala; stock-la irukka close-ana models idho.",
                 "none": "Idhukku match kedaikkala. Video call-la namma team paathu solluvaanga."},
}


def quick_text(lang: str, action: str, found_something: bool) -> tuple[str, list] | None:
    texts = QUICK.get(lang)
    if not texts or action not in texts:
        return None
    key = "no_offers" if action == "offers" and not found_something else action
    return texts[key], texts["chips"]