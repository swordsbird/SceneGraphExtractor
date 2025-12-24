"""
Infographic Title Generator - LLM Analyzer
Use LLM to analyze title structure and recommend suitable templates
"""

import json
import requests
from typing import Dict, List, Optional

try:
    from config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL
except ImportError:
    print("⚠️  警告: config.py 未找到，请从 config.example.py 复制并配置")
    LLM_API_KEY = None
    LLM_BASE_URL = 'https://aihubmix.com/v1'
    LLM_MODEL = 'deepseek-v3.2'


class LLMAnalyzer:
    """LLM Title Analyzer"""
    
    def __init__(self, api_key=None, base_url=None, model=None):
        """
        Initialize LLM analyzer
        
        Args:
            api_key: API key (default uses config.py)
            base_url: API base URL (default uses config.py)
            model: Model name (default uses config.py)
        """
        # Use provided API configuration or fall back to config.py
        self.api_key = api_key or LLM_API_KEY
        self.base_url = base_url or LLM_BASE_URL
        self.model = model or LLM_MODEL
    
    def recommend_template(self, title: str, has_description: bool = True) -> Dict:
        """
        Analyze title and recommend suitable template with splitting scheme
        
        Args:
            title: Main title text
            has_description: Whether description is provided
        
        Returns:
            Dictionary containing:
            {
                'recommended_template': 'template_name',
                'title_split': ['line1', 'line2', ...],
                'reasoning': 'explanation'
            }
        """
        return self._analyze_with_llm(title, has_description)
    
    def recommend_top_k_templates(self, title: str, all_templates_info: list, top_k: int = 3) -> Dict:
        """
        Analyze title and recommend top-k suitable templates with splitting schemes
        
        Args:
            title: Main title text
            all_templates_info: List of template info dicts with name, description, segment_roles, segments
            top_k: Number of templates to recommend (default 3)
        
        Returns:
            Dictionary containing:
            {
                'recommendations': [
                    {
                        'template_name': 'template1',
                        'title_split': ['line1', 'line2', ...],
                        'paraphrased_title': 'Restructured title or null',
                        'confidence': 0.95,
                        'reasoning': 'explanation'
                    },
                    ...
                ]
            }
        """
        return self._analyze_with_llm_top_k(title, all_templates_info, top_k)
    
    
    def _analyze_with_llm(self, title: str, has_description: bool) -> Dict:
        """
        Use LLM API to analyze and recommend template
        """
        # Build prompt
        prompt = self._build_recommendation_prompt(title, has_description)
        
        # Call LLM API
        try:
            response = self._query_llm(prompt)
            
            if response:
                # Parse JSON response
                try:
                    # Try to clean possible markdown code blocks
                    cleaned_response = response.strip()
                    if cleaned_response.startswith('```'):
                        lines = cleaned_response.split('\n')
                        cleaned_response = '\n'.join(lines[1:-1] if lines[-1].strip() == '```' else lines[1:])
                        cleaned_response = cleaned_response.replace('```json', '').replace('```', '').strip()
                    
                    result = json.loads(cleaned_response)
                    
                    # Validate return format
                    if 'recommended_template' in result and 'title_split' in result:
                        # Validate template name
                        if result['recommended_template'] in self.available_templates:
                            return result
                        else:
                            print(f"❌ Unknown template '{result['recommended_template']}'")
                            return None
                    else:
                        print("❌ LLM response missing required fields")
                        return None
                        
                except json.JSONDecodeError as e:
                    print(f"❌ LLM response is not valid JSON")
                    print(f"Response: {response[:200]}...")
                    return None
            else:
                print("❌ LLM API failed")
                return None
                
        except Exception as e:
            print(f"❌ LLM analysis error: {e}")
            return None
    
    def _query_llm(self, prompt: str) -> Optional[str]:
        """
        Query LLM API
        
        Args:
            prompt: Prompt to send to LLM
        
        Returns:
            str: LLM response content
        """
        headers = {
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json'
        }
        
        data = {
            'model': self.model,
            'messages': [
                {
                    'role': 'system', 
                    'content': 'You are a professional infographic design assistant, skilled at analyzing title structure and visual hierarchy. Always return valid JSON format only, without any markdown formatting or extra text.'
                },
                {
                    'role': 'user', 
                    'content': prompt
                }
            ],
            'temperature': 0.3
        }
        
        try:
            response = requests.post(
                f'{self.base_url}/chat/completions',
                headers=headers,
                json=data,
                timeout=30
            )
            response.raise_for_status()
            
            result = response.json()
            return result['choices'][0]['message']['content'].strip()
            
        except requests.exceptions.Timeout:
            print("❌ LLM API timeout")
            return None
        except requests.exceptions.HTTPError as e:
            print(f"❌ LLM API HTTP error: {e}")
            if hasattr(e.response, 'text'):
                print(f"   Response: {e.response.text[:200]}")
            return None
        except requests.exceptions.RequestException as e:
            print(f"❌ LLM API request error: {e}")
            return None
        except KeyError as e:
            print(f"❌ LLM API response format error: {e}")
            return None
    