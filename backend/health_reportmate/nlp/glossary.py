"""
Plain-language lexicon for common radiology / ultrasound terms.
Each entry: term -> (short plain name, simple meaning, level_if_present, who_to_see)
level: 0 = usually harmless, 1 = mention at next visit, 2 = doctor should review soon, 3 = urgent
Longest terms are matched first, so 'pleural effusion' wins over 'effusion'.
"""

GLOSSARY = {
    # ---------- chest ----------
    "pneumothorax": ("collapsed lung (air leak)", "Air has leaked into the space around the lung, which can make the lung collapse.", 3, "Emergency doctor"),
    "pleural effusion": ("fluid around the lungs", "Fluid has collected between the lung and the chest wall. Doctors look for the cause, such as infection, heart or kidney problems.", 2, "Chest physician"),
    "consolidation": ("lung infection patch", "A part of the lung is filled with fluid or pus instead of air, often seen in pneumonia.", 2, "Chest physician"),
    "pneumonia": ("lung infection", "An infection that inflames the air sacs of the lungs.", 2, "Chest physician"),
    "ground glass opacit": ("hazy area in the lung", "A faint hazy patch in the lung. It can be due to infection, inflammation or other causes.", 2, "Chest physician"),
    "ground-glass opacit": ("hazy area in the lung", "A faint hazy patch in the lung. It can be due to infection, inflammation or other causes.", 2, "Chest physician"),
    "opacity": ("shadow on the scan", "A whiter area on the X-ray/CT than expected. It needs to be matched with symptoms.", 1, "Chest physician"),
    "opacities": ("shadows on the scan", "Whiter areas on the X-ray/CT than expected. They need to be matched with symptoms.", 1, "Chest physician"),
    "infiltrate": ("patchy change in the lung", "An area where something (fluid, cells) has spread into the lung tissue.", 2, "Chest physician"),
    "atelectasis": ("partly deflated lung area", "A small part of the lung is not fully expanded. Often mild and improves with breathing exercises.", 1, "Chest physician"),
    "cardiomegaly": ("enlarged heart", "The heart looks bigger than normal on the image. A heart check-up (ECG/echo) is usually advised.", 2, "Cardiologist"),
    "emphysema": ("damaged air sacs in lungs", "The tiny air sacs of the lungs are damaged, often linked to smoking.", 2, "Chest physician"),
    "fibrosis": ("scarring", "Some tissue has become scarred and stiff.", 2, "Specialist doctor"),
    "fibrotic": ("scarred", "Some tissue shows scarring.", 1, "Specialist doctor"),
    "bronchiectasis": ("widened airways", "Some air tubes in the lungs are permanently widened, which can trap mucus.", 2, "Chest physician"),
    "costophrenic angle": ("bottom corner of the lung", "The lower corner of the lung on an X-ray; blunting can mean a little fluid.", 1, "Chest physician"),
    "hilar": ("centre of the lungs", "The area where blood vessels and airways enter the lungs.", 0, ""),
    "pulmonary embolism": ("blood clot in the lung", "A blood clot is blocking a blood vessel in the lung. This is an emergency.", 3, "Emergency doctor"),
    "nodule": ("small spot / lump", "A small round spot. Most are harmless, but doctors may repeat the scan to check it does not grow.", 2, "Specialist doctor"),
    "mass": ("lump / growth", "An abnormal lump. Further tests are needed to know what it is.", 3, "Specialist doctor (oncology)"),
    "tuberculosis": ("TB infection", "Signs of tuberculosis, a treatable lung infection.", 2, "Chest physician"),
    "koch": ("TB infection", "Signs of tuberculosis (Koch's), a treatable infection.", 2, "Chest physician"),

    # ---------- abdomen / ultrasound ----------
    "fatty liver": ("fat in the liver", "Extra fat has built up in the liver. Diet, exercise and weight control usually help.", 1, "Physician / Gastroenterologist"),
    "hepatic steatosis": ("fat in the liver", "Extra fat has built up in the liver. Diet, exercise and weight control usually help.", 1, "Physician / Gastroenterologist"),
    "fatty infiltration": ("fat in the liver", "Extra fat has built up in the liver. Diet, exercise and weight control usually help.", 1, "Physician / Gastroenterologist"),
    "hepatomegaly": ("enlarged liver", "The liver is bigger than usual.", 2, "Gastroenterologist"),
    "splenomegaly": ("enlarged spleen", "The spleen is bigger than usual; it can happen with infections or blood conditions.", 2, "Physician"),
    "cirrhosis": ("scarred liver", "Long-term liver damage with scarring.", 3, "Gastroenterologist / Hepatologist"),
    "cholelithiasis": ("gallstones", "Stones in the gallbladder. Many cause no problems; pain after fatty food is a common sign.", 1, "General surgeon"),
    "gallstone": ("gallstones", "Stones in the gallbladder. Many cause no problems; pain after fatty food is a common sign.", 1, "General surgeon"),
    "calculus": ("stone", "A hard stone has formed (for example in the kidney or gallbladder).", 1, "Urologist / Surgeon"),
    "calculi": ("stones", "Hard stones have formed (for example in the kidney or gallbladder).", 1, "Urologist / Surgeon"),
    "nephrolithiasis": ("kidney stones", "Stones in the kidney. Drinking more water often helps small ones.", 1, "Urologist"),
    "renal calculus": ("kidney stone", "A stone in the kidney. Drinking more water often helps small ones.", 1, "Urologist"),
    "hydronephrosis": ("swollen kidney (blocked urine)", "The kidney is swollen because urine is not draining well, often due to a stone or blockage.", 2, "Urologist"),
    "cholecystitis": ("inflamed gallbladder", "The gallbladder is swollen and irritated, often due to stones.", 2, "General surgeon"),
    "ascites": ("fluid in the tummy", "Fluid has collected inside the abdomen.", 2, "Physician"),
    "free fluid": ("fluid in the tummy", "Some loose fluid is seen inside the abdomen or pelvis.", 1, "Physician"),
    "cyst": ("fluid-filled sac", "A small bag filled with fluid. Simple cysts are usually harmless.", 0, ""),
    "cysts": ("fluid-filled sacs", "Small bags filled with fluid. Simple cysts are usually harmless.", 0, ""),
    "polyp": ("small growth on lining", "A small growth from an inner lining. Most are harmless but may be watched.", 1, "Specialist doctor"),
    "fibroid": ("fibroid (non-cancer lump in womb)", "A common, usually non-cancerous muscle lump in the uterus.", 1, "Gynaecologist"),
    "bulky uterus": ("larger womb", "The uterus is a little larger than usual.", 1, "Gynaecologist"),
    "ovarian cyst": ("cyst in the ovary", "A fluid-filled sac in the ovary. Many go away on their own.", 1, "Gynaecologist"),
    "polycystic": ("many small cysts (PCOS pattern)", "The ovary has many small follicles, a pattern seen in PCOS.", 1, "Gynaecologist"),
    "prostatomegaly": ("enlarged prostate", "The prostate gland is bigger, common with age; it can affect urine flow.", 1, "Urologist"),
    "appendicitis": ("inflamed appendix", "The appendix is inflamed. This usually needs urgent care.", 3, "Emergency surgeon"),
    "bowel obstruction": ("blocked intestine", "The intestine is blocked. This needs urgent care.", 3, "Emergency surgeon"),
    "free air": ("air leak in the abdomen", "Air outside the bowel can mean a tear. This is an emergency.", 3, "Emergency surgeon"),
    "pneumoperitoneum": ("air leak in the abdomen", "Air outside the bowel can mean a tear. This is an emergency.", 3, "Emergency surgeon"),
    "aneurysm": ("bulging blood vessel", "A blood vessel wall is ballooning out.", 2, "Vascular surgeon"),
    "thrombosis": ("blood clot", "A blood clot has formed in a blood vessel.", 3, "Doctor (urgent)"),
    "thrombus": ("blood clot", "A blood clot has formed in a blood vessel.", 3, "Doctor (urgent)"),
    "ectopic pregnancy": ("pregnancy outside the womb", "The pregnancy is outside the uterus. This is an emergency.", 3, "Emergency gynaecologist"),

    # ---------- brain / spine / bones ----------
    "haemorrhage": ("bleeding", "There is bleeding.", 3, "Emergency doctor"),
    "hemorrhage": ("bleeding", "There is bleeding.", 3, "Emergency doctor"),
    "infarct": ("area damaged by blocked blood supply (stroke)", "A part of tissue did not get enough blood (for the brain this is a stroke).", 3, "Neurologist (urgent)"),
    "ischemi": ("reduced blood supply", "A part of the body is not getting enough blood.", 2, "Specialist doctor"),
    "ischaemi": ("reduced blood supply", "A part of the body is not getting enough blood.", 2, "Specialist doctor"),
    "midline shift": ("brain pushed to one side", "Pressure is pushing the brain off-centre. This is an emergency.", 3, "Emergency neurosurgeon"),
    "fracture": ("broken bone", "A bone has a break or crack.", 2, "Orthopaedic doctor"),
    "disc bulge": ("bulging spinal disc", "A cushion between the spine bones is bulging slightly; common and often managed with exercise.", 1, "Orthopaedic / Spine specialist"),
    "disc herniation": ("slipped disc", "The cushion between spine bones has pushed out and may press on a nerve.", 2, "Spine specialist"),
    "disc prolapse": ("slipped disc", "The cushion between spine bones has pushed out and may press on a nerve.", 2, "Spine specialist"),
    "osteophyte": ("bone spurs", "Small bony outgrowths from wear and tear with age.", 0, ""),
    "spondylosis": ("wear-and-tear of the spine", "Age-related wear of the spine bones and discs.", 1, "Orthopaedic doctor"),
    "degenerative": ("age-related wear and tear", "Changes from normal ageing and use.", 0, ""),
    "stenosis": ("narrowing", "A passage (blood vessel or spinal canal) is narrower than normal.", 2, "Specialist doctor"),
    "osteopenia": ("slightly weak bones", "Bone density is lower than normal (before osteoporosis).", 1, "Physician"),
    "osteoporosis": ("weak, thin bones", "Bones have become thin and can break more easily.", 2, "Orthopaedic / Physician"),
    "lytic lesion": ("area of bone loss", "An area where bone has been eaten away; needs further tests.", 2, "Orthopaedic / Oncology"),
    "sclerotic": ("hardened area", "A denser/harder area of bone or tissue.", 1, "Specialist doctor"),
    "edema": ("swelling (fluid)", "Extra fluid is causing swelling.", 1, "Physician"),
    "oedema": ("swelling (fluid)", "Extra fluid is causing swelling.", 1, "Physician"),

    # ---------- general descriptors ----------
    "lymphadenopathy": ("swollen lymph nodes", "Glands that fight infection are enlarged; often due to infection.", 2, "Physician"),
    "calcification": ("calcium deposit", "Small calcium deposits, often from old healed changes; usually harmless.", 0, ""),
    "calcified": ("calcium deposit", "Small calcium deposits, often from old healed changes; usually harmless.", 0, ""),
    "lesion": ("abnormal area", "An area that looks different from normal tissue; the doctor will decide if more tests are needed.", 2, "Specialist doctor"),
    "malignan": ("possible cancer", "Features that could mean cancer. Further tests (like a biopsy) are needed to confirm.", 3, "Oncologist"),
    "metasta": ("cancer spread", "Signs that cancer may have spread.", 3, "Oncologist"),
    "neoplasm": ("growth / tumour", "A new abnormal growth; it may be harmless or not.", 3, "Oncologist"),
    "benign": ("not cancer", "Not cancer.", 0, ""),
    "thickening": ("thickened wall", "The wall/lining is thicker than usual.", 1, "Specialist doctor"),
    "inflammation": ("inflammation", "Redness/swelling from the body's reaction to injury or infection.", 1, "Physician"),
    "hypoechoic": ("darker area on ultrasound", "An area that looks darker on ultrasound; its meaning depends on the organ.", 1, ""),
    "hyperechoic": ("brighter area on ultrasound", "An area that looks brighter on ultrasound, e.g. fat, stone or calcium.", 0, ""),
    "anechoic": ("fluid-filled (black) area", "Looks black on ultrasound, which means it contains fluid.", 0, ""),
    "echogenic": ("bright on ultrasound", "Looks brighter on ultrasound.", 0, ""),
    "increased echogenicity": ("brighter than normal", "The organ looks brighter than usual on ultrasound (in the liver this often means fat).", 1, ""),
}

NORMAL_PHRASES = [
    "unremarkable", "within normal limits", "normal in size", "normal size", "normal study",
    "no abnormality detected", "no abnormality", "nad", "appears normal", "appear normal",
    "is normal", "are normal", "normal echotexture", "normal echopattern", "clear", "intact",
    "well maintained", "preserved",
]

CRITICAL_TERMS = [k for k, v in GLOSSARY.items() if v[2] >= 3]

_SORTED = sorted(GLOSSARY.keys(), key=len, reverse=True)


def find_terms(sentence: str):
    """Yield (term, start, end) for glossary terms in the sentence, longest match first, no overlaps."""
    import re
    low = sentence.lower()
    taken = []
    out = []
    for term in _SORTED:
        for m in re.finditer(r"(?<![a-z])" + re.escape(term), low):
            s, e = m.start(), m.end()
            if any(not (e <= a or s >= b) for a, b in taken):
                continue
            taken.append((s, e))
            out.append((term, s, e))
    return sorted(out, key=lambda x: x[1])
