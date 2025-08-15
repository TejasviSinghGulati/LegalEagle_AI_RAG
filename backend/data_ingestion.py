"""
Data ingestion script for IPC sections
Takes care of parsing and chunking the legal text
"""

import json
import re
import requests
from typing import List, Dict, Any
from dataclasses import dataclass, asdict
from tqdm import tqdm
import logging
from pathlib import Path
import config

logging.basicConfig(level=config.LOG_LEVEL)
logger = logging.getLogger(__name__)

@dataclass
class IPCSection:
    """Simple data structure for an IPC section"""
    section_number: str
    section_title: str
    chapter: str
    chapter_title: str
    content: str
    keywords: List[str]
    cross_references: List[str]
    
    def to_dict(self):
        return asdict(self)

class IPCParser:
    """Parses IPC text and extracts useful info"""
    
    def __init__(self):
        self.sections = []
        self.chapter_mapping = {}
    
    def extract_section_number(self, text: str) -> str:
        """Pull out section numbers from text"""
        pattern = r'Section\s+(\d+[A-Z]?)'
        match = re.search(pattern, text, re.IGNORECASE)
        return match.group(1) if match else ""
    
    def extract_cross_references(self, text: str) -> List[str]:
        """Find references to other sections"""
        pattern = r'Section\s+(\d+[A-Z]?)'
        matches = re.findall(pattern, text, re.IGNORECASE)
        return list(set(matches))  # remove duplicates
    
    def extract_keywords(self, text: str) -> List[str]:
        """Extract important legal terms - built this list over time"""
        keywords = []
        # Legal terms I've seen come up a lot
        legal_terms = [
            'murder', 'theft', 'assault', 'kidnapping', 'rape', 'fraud',
            'forgery', 'defamation', 'trespass', 'criminal', 'punishment',
            'imprisonment', 'fine', 'offense', 'guilty', 'liable', 'unlawful',
            'intention', 'knowledge', 'voluntarily', 'dishonestly', 'fraudulently',
            'wrongful', 'malicious', 'grievous hurt', 'simple hurt', 'death'
        ]
        
        text_lower = text.lower()
        for term in legal_terms:
            if term in text_lower:
                keywords.append(term)
        
        return keywords
    
    def parse_sample_ipc_data(self) -> List[IPCSection]:
        """
        Parse some sample IPC data for now
        TODO: Eventually need to parse the full IPC document
        """
        
        # Hand-picked important sections for testing
        sample_sections = [
            {
                "section": "302",
                "title": "Punishment for murder",
                "chapter": "XVI",
                "chapter_title": "Of Offences Affecting The Human Body",
                "content": "Whoever commits murder shall be punished with death, or imprisonment for life, and shall also be liable to fine."
            },
            {
                "section": "304",
                "title": "Punishment for culpable homicide not amounting to murder",
                "chapter": "XVI", 
                "chapter_title": "Of Offences Affecting The Human Body",
                "content": "Whoever commits culpable homicide not amounting to murder shall be punished with imprisonment for life, or imprisonment of either description for a term which may extend to ten years, and shall also be liable to fine, if the act by which the death is caused is done with the intention of causing death, or of causing such bodily injury as is likely to cause death."
            },
            {
                "section": "378",
                "title": "Theft",
                "chapter": "XVII",
                "chapter_title": "Of Offences Against Property", 
                "content": "Whoever, intending to take dishonestly any moveable property out of the possession of any person without that person's consent, moves that property in order to such taking, is said to commit theft."
            },
            {
                "section": "379",
                "title": "Punishment for theft",
                "chapter": "XVII",
                "chapter_title": "Of Offences Against Property",
                "content": "Whoever commits theft shall be punished with imprisonment of either description for a term which may extend to three years, or with fine, or with both."
            },
            {
                "section": "420",
                "title": "Cheating and dishonestly inducing delivery of property",
                "chapter": "XVII",
                "chapter_title": "Of Offences Against Property",
                "content": "Whoever cheats and thereby dishonestly induces the person deceived to deliver any property to any person, or to make, alter or destroy the whole or any part of a valuable security, or anything which is signed or sealed, and which is capable of being converted into a valuable security, shall be punished with imprisonment of either description for a term which may extend to seven years, and shall also be liable to fine."
            },
            {
                "section": "354",
                "title": "Assault or criminal force to woman with intent to outrage her modesty",
                "chapter": "XVI",
                "chapter_title": "Of Offences Affecting The Human Body",
                "content": "Whoever assaults or uses criminal force to any woman, intending to outrage or knowing it to be likely that he will thereby outrage her modesty, shall be punished with imprisonment of either description for a term which may extend to two years, or with fine, or with both."
            },
            {
                "section": "363", 
                "title": "Punishment for kidnapping",
                "chapter": "XVI",
                "chapter_title": "Of Offences Affecting The Human Body",
                "content": "Whoever kidnaps any person from India or from lawful guardianship, shall be punished with imprisonment of either description for a term which may extend to seven years, and shall also be liable to fine."
            },
            {
                "section": "406",
                "title": "Punishment for criminal breach of trust",
                "chapter": "XVII",
                "chapter_title": "Of Offences Against Property",
                "content": "Whoever commits criminal breach of trust shall be punished with imprisonment of either description for a term which may extend to three years, or with fine, or with both."
            },
            {
                "section": "499",
                "title": "Defamation",
                "chapter": "XXI",
                "chapter_title": "Of Defamation",
                "content": "Whoever, by words either spoken or intended to be read, or by signs or by visible representations, makes or publishes any imputation concerning any person intending to harm, or knowing or having reason to believe that such imputation will harm, the reputation of such person, is said, except in the cases hereinafter expected, to defame that person."
            },
            {
                "section": "500",
                "title": "Punishment for defamation", 
                "chapter": "XXI",
                "chapter_title": "Of Defamation",
                "content": "Whoever defames another shall be punished with simple imprisonment for a term which may extend to two years, or with fine, or with both."
            }
        ]
        
        parsed_sections = []
        
        for section_data in sample_sections:
            content = section_data["content"]
            
            section = IPCSection(
                section_number=section_data["section"],
                section_title=section_data["title"],
                chapter=section_data["chapter"],
                chapter_title=section_data["chapter_title"],
                content=content,
                keywords=self.extract_keywords(content),
                cross_references=self.extract_cross_references(content)
            )
            
            parsed_sections.append(section)
        
        return parsed_sections
    
    def create_chunks(self, sections: List[IPCSection]) -> List[Dict[str, Any]]:
        """Break down sections into searchable chunks"""
        chunks = []
        
        for section in sections:
            # Main chunk with the full section
            chunk = {
                "chunk_id": f"ipc_section_{section.section_number}",
                "text": f"Section {section.section_number} - {section.section_title}\n\n{section.content}",
                "metadata": {
                    "section_number": section.section_number,
                    "section_title": section.section_title,
                    "chapter": section.chapter,
                    "chapter_title": section.chapter_title,
                    "keywords": ", ".join(section.keywords),  # Join list to string
                    "cross_references": ", ".join(section.cross_references),  # Join list to string
                    "type": "primary_section"
                }
            }
            chunks.append(chunk)
            
            # Break up long sections into smaller pieces
            if len(section.content) > config.CHUNK_SIZE:
                sentences = section.content.split('. ')
                current_chunk = ""
                chunk_index = 0
                
                for sentence in sentences:
                    if len(current_chunk) + len(sentence) <= config.CHUNK_SIZE:
                        current_chunk += sentence + ". "
                    else:
                        if current_chunk:
                            sub_chunk = {
                                "chunk_id": f"ipc_section_{section.section_number}_part_{chunk_index}",
                                "text": current_chunk.strip(),
                                "metadata": {
                                    "section_number": section.section_number,
                                    "section_title": section.section_title,
                                    "chapter": section.chapter,
                                    "chapter_title": section.chapter_title,
                                    "keywords": ", ".join(self.extract_keywords(current_chunk)),
                                    "cross_references": ", ".join(self.extract_cross_references(current_chunk)),
                                    "type": "sub_section",
                                    "part_index": chunk_index
                                }
                            }
                            chunks.append(sub_chunk)
                            chunk_index += 1
                            current_chunk = sentence + ". "
                
                # Don't forget the last chunk
                if current_chunk:
                    sub_chunk = {
                        "chunk_id": f"ipc_section_{section.section_number}_part_{chunk_index}",
                        "text": current_chunk.strip(),
                        "metadata": {
                            "section_number": section.section_number,
                            "section_title": section.section_title,
                            "chapter": section.chapter,
                            "chapter_title": section.chapter_title,
                            "keywords": ", ".join(self.extract_keywords(current_chunk)),
                            "cross_references": ", ".join(self.extract_cross_references(current_chunk)),
                            "type": "sub_section",
                            "part_index": chunk_index
                        }
                    }
                    chunks.append(sub_chunk)
        
        return chunks

def ingest_ipc_data():
    """Main function to load and process IPC data"""
    logger.info("Starting data ingestion...")
    
    # Set up parser
    parser = IPCParser()
    
    # Parse the sections
    logger.info("Parsing IPC sections...")
    sections = parser.parse_sample_ipc_data()
    logger.info(f"Got {len(sections)} sections")
    
    # Create chunks for searching
    logger.info("Creating chunks...")
    chunks = parser.create_chunks(sections)
    logger.info(f"Created {len(chunks)} chunks")
    
    # Save everything
    Path(config.PROCESSED_DATA_PATH).mkdir(parents=True, exist_ok=True)
    
    # Save sections as JSON
    sections_dict = [s.to_dict() for s in sections]
    with open(f"{config.PROCESSED_DATA_PATH}/ipc_sections.json", 'w') as f:
        json.dump(sections_dict, f, indent=2)
    
    # Save chunks as JSON
    with open(f"{config.PROCESSED_DATA_PATH}/ipc_chunks.json", 'w') as f:
        json.dump(chunks, f, indent=2)
    
    logger.info(f"Saved data to {config.PROCESSED_DATA_PATH}")
    
    return chunks, sections

if __name__ == "__main__":
    chunks, sections = ingest_ipc_data()
    print(f"Done! Processed {len(sections)} sections into {len(chunks)} chunks")