import re

def clean_resume_text(raw_text: str) -> str:
    """
    Cleans raw resume text deterministically.
    - Normalizes whitespace
    - Removes excessive line breaks
    - Converts to lowercase for easier matching
    Note: Does NOT remove punctuation heavily to preserve skills like C++, .NET, Node.js.
    """
    if not raw_text:
        return ""
        
    # Replace carriage returns with newlines
    text = raw_text.replace('\r\n', '\n').replace('\r', '\n')
    
    # Replace tabs and multiple spaces with a single space (except keep newlines intact)
    text = re.sub(r'[ \t]+', ' ', text)
    
    # Remove spaces at the beginning and end of lines
    text = re.sub(r'^ +| +$', '', text, flags=re.MULTILINE)
    
    # Remove excessive line breaks (more than 2 to just 2)
    text = re.sub(r'\n{3,}', '\n\n', text)
    
    # Convert to lowercase for deterministic case-insensitive matching
    text = text.lower()
    
    return text.strip()
