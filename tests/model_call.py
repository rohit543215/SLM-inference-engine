"""
Collaborative AI Coding System - Using Ollama
Qwen and Dolphin work together using your existing Ollama models
"""

import aiohttp
import requests
import json
import os
import re
import time
import asyncio
import aiohttp
from datetime import datetime
from colorama import init, Fore, Style

# Initialize colorama
init(autoreset=True)

# ─── CONFIGURATION ──────────────────────────────────────────────────────────

# Ollama API endpoint
OLLAMA_URL = "http://localhost:11434/api/generate"

# Your Ollama model names
MODEL_CONFIGS = {
    "qwen": {
        "name": "qwen2.5-coder:1.5b",  # Or whatever you named it in Ollama
        "color": Fore.CYAN
    },
    "dolphin": {
        "name": "nchapman/dolphin3.0-qwen2.5:1.5b",  # Or your dolphin model name
        "color": Fore.MAGENTA
    }
}

BASE_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "collaborative_website")

# ─── TASK ──────────────────────────────────────────────────────────────

# ─── TASK ──────────────────────────────────────────────────────────────

TASK = {
    "name": "Modern Todo List Application",
    "prompt": """Create a beautiful, production-ready todo list application with the following files:

1. index.html - Main HTML with:
   - Modern, sleek design with gradient backgrounds
   - Smooth animations and transitions
   - Header with app name and icon
   - Statistics section showing: Total, Completed, Pending tasks
   - Clean input field with add button (with icon)
   - Filter buttons: All, Active, Completed
   - Each todo item should have: checkbox, task text, delete button (with icon)
   - Footer showing items left and clear completed button
   - Empty state message when no tasks
   - Fully responsive for all devices

2. style.css - Premium CSS with:
   - Beautiful gradient background
   - Glass-morphism or modern card design
   - Smooth hover effects
   - Checkbox animation on completion
   - Delete button with fade animation
   - Dark/light color scheme consideration
   - Custom scrollbar styling
   - Professional typography using Google Fonts

3. script.js - Robust JavaScript with:
   - Add, complete, and delete todo functionality
   - Filter todos (All, Active, Completed)
   - Local storage persistence
   - Real-time stats update
   - Keyboard support (Enter to add)
   - Double-click to edit todo text
   - Clear completed todos
   - Smooth animations when adding/removing
   - Input validation (no empty todos)
   - Character limit for todo items

Make it look like a professional SaaS application. Include Font Awesome icons for better visuals. Use clean, well-commented code.
"""
}

# ─── OLLAMA STREAMING VISUALIZER ──────────────────────────────────────────

class TokenStreamVisualizer:
    """Visualizes token generation from Ollama in real-time"""
    
    def __init__(self, model_name: str):
        self.model_name = model_name
        self.token_count = 0
        self.start_time = None
        self.color = MODEL_CONFIGS.get(model_name, {}).get("color", Fore.WHITE)
        self.buffer = []
        
    def start(self):
        """Start the visualization"""
        self.start_time = time.time()
        self.token_count = 0
        self.buffer = []
        print(f"\n{self.color}╔══════════════════════════════════════════════════════════════╗")
        print(f"{self.color}║ {self.model_name.upper()} generating via Ollama...{self.color}║")
        print(f"{self.color}╚══════════════════════════════════════════════════════════════╝")
        print(f"{self.color}┌─ Tokens Streaming ──────────────────────────────────────────┐")
        
    def update(self, token: str):
        """Update display with new token"""
        self.token_count += 1
        self.buffer.append(token)
        
        # Print token with color
        print(f"{self.color}│ {token}", end="", flush=True)
        
        # Every 50 tokens, add newline
        if self.token_count % 50 == 0:
            print(f"{self.color} │")
            
    def finish(self):
        """Finish visualization"""
        elapsed = time.time() - self.start_time
        print(f"\n{self.color}└─────────────────────────────────────────────────────────────────┘")
        print(f"{self.color}✅ Generated {self.token_count} tokens in {elapsed:.2f}s")
        if elapsed > 0:
            print(f"{self.color}⚡ Speed: {self.token_count/elapsed:.2f} tokens/sec")
        print("")
        return ''.join(self.buffer)

# ─── OLLAMA API CALL ────────────────────────────────────────────────────

async def generate_with_ollama(model_name: str, prompt: str, visualizer: TokenStreamVisualizer):
    """
    Generate text using Ollama with real-time streaming
    """
    # Get the actual Ollama model name
    ollama_model = MODEL_CONFIGS[model_name]["name"]
    
    payload = {
        "model": ollama_model,
        "prompt": prompt,
        "stream": True,
        "options": {
            "temperature": 0.3,
            "top_p": 0.95,
            "num_predict": 1500
        }
    }
    
    full_response = ""
    visualizer.start()
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(OLLAMA_URL, json=payload, timeout=120) as response:
                if response.status != 200:
                    print(f"{Fore.RED}❌ Error {response.status} for {model_name}")
                    return None
                
                # Process streaming response
                async for line in response.content:
                    if line:
                        try:
                            data = json.loads(line.decode('utf-8'))
                            token = data.get('response', '')
                            if token:
                                visualizer.update(token)
                                full_response += token
                            
                            # Check if done
                            if data.get('done', False):
                                break
                                
                        except json.JSONDecodeError:
                            continue
        
        visualizer.finish()
        return full_response
        
    except Exception as e:
        print(f"{Fore.RED}❌ Error streaming from {model_name}: {e}")
        return None

# ─── COLLABORATIVE IDE ───────────────────────────────────────────────────

class CollaborativeIDE:
    """Manages collaborative code generation between models"""
    
    def __init__(self):
        self.task = TASK
        
    def extract_files(self, response: str) -> dict:
        """Extract code blocks from response"""
        if not response:
            return {}
        
        # Look for code blocks
        pattern = r'```(?:html|css|javascript|python)?\s*\n(.*?)```'
        matches = re.findall(pattern, response, re.DOTALL)
        
        # If no code blocks, try to guess by content
        if not matches:
            # Check if it looks like HTML
            if '<!DOCTYPE html>' in response or '<html' in response:
                return {"index.html": response}
            # Check if it looks like CSS
            elif 'body {' in response or '}' in response:
                return {"style.css": response}
            # Check if it looks like JavaScript
            elif 'function' in response or 'const' in response or 'let' in response:
                return {"script.js": response}
            else:
                return {"index.html": response}
        
        # Map to file names
        files = {}
        names = ["index.html", "style.css", "script.js"]
        for i, code in enumerate(matches[:3]):
            files[names[i]] = code.strip()
        
        return files
    
    def merge_code(self, files1: dict, files2: dict) -> dict:
        """Merge code from both models"""
        merged = {}
        all_files = set(files1.keys()) | set(files2.keys())
        
        for fname in all_files:
            code1 = files1.get(fname, "")
            code2 = files2.get(fname, "")
            
            if not code1:
                merged[fname] = code2
            elif not code2:
                merged[fname] = code1
            else:
                # Use the longer/more complete version
                merged[fname] = code1 if len(code1) >= len(code2) else code2
        
        return merged
    
    def save_website(self, files: dict) -> str:
        """Save the generated website"""
        if not files:
            return None
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base_dir = os.path.join(BASE_DIR, f"website_{timestamp}")
        os.makedirs(base_dir, exist_ok=True)
        
        for fname, content in files.items():
            if content:
                path = os.path.join(base_dir, fname)
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(content)
                print(f"{Fore.GREEN}💾 Saved {fname}")
        
        # Create README
        readme_path = os.path.join(base_dir, "README.md")
        with open(readme_path, 'w', encoding='utf-8') as f:
            f.write(f"""# Collaborative Website

## Generated by Qwen + Dolphin using Ollama

**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

### Files:
- `index.html` - Main HTML structure
- `style.css` - Styling and design  
- `script.js` - Interactive functionality

### How to View:
1. Open `index.html` in your web browser
2. Explore the interactive features

### Collaborative Process:
Both AI models (Qwen and Dolphin) worked together to create this website.
Each contributed their strengths to produce the best possible result.
""")
        
        print(f"{Fore.CYAN}✅ Website saved to: {base_dir}")
        return base_dir

# ─── CHECK OLLAMA ──────────────────────────────────────────────────────

def check_ollama():
    """Check if Ollama is running and models are available"""
    try:
        # Check if Ollama is running
        response = requests.get("http://localhost:11434/api/tags")
        if response.status_code == 200:
            models = response.json().get('models', [])
            model_names = [m['name'] for m in models]
            print(f"{Fore.GREEN}✅ Ollama is running!")
            print(f"{Fore.CYAN}📦 Available models: {', '.join(model_names)}")
            
            # Check if our models exist
            for key, config in MODEL_CONFIGS.items():
                model_name = config['name']
                if any(model_name in m for m in model_names):
                    print(f"{Fore.GREEN}  ✅ {key} ({model_name}) available")
                else:
                    print(f"{Fore.YELLOW}  ⚠️ {key} ({model_name}) not found. Will try anyway.")
            
            return True
        else:
            print(f"{Fore.RED}❌ Ollama returned error: {response.status_code}")
            return False
    except requests.exceptions.ConnectionError:
        print(f"{Fore.RED}❌ Cannot connect to Ollama. Is it running?")
        print(f"{Fore.YELLOW}💡 Start Ollama with: ollama serve")
        return False

# ─── MAIN FUNCTION ──────────────────────────────────────────────────────

async def main():
    """Main entry point"""
    
    print(f"\n{Fore.CYAN}{'='*70}")
    print(f"{Fore.CYAN}🤝 COLLABORATIVE AI CODING STUDIO")
    print(f"{Fore.CYAN}{'='*70}")
    print(f"{Fore.YELLOW}Qwen 🤖 + Dolphin 🐬 working together using Ollama")
    print(f"{Fore.YELLOW}No downloads needed - using your existing models!")
    print(f"{Fore.CYAN}{'='*70}\n")
    
    # Check Ollama
    if not check_ollama():
        print(f"{Fore.RED}❌ Please start Ollama first: ollama serve")
        return
    
    print(f"\n{Fore.GREEN}🚀 Starting collaborative coding session...\n")
    
    # Create visualizers
    qwen_vis = TokenStreamVisualizer("qwen")
    dolphin_vis = TokenStreamVisualizer("dolphin")
    
    # Generate from both models simultaneously
    print(f"{Fore.YELLOW}🤖 Qwen generating...")
    qwen_task = generate_with_ollama("qwen", TASK["prompt"], qwen_vis)
    
    print(f"\n{Fore.YELLOW}🐬 Dolphin generating...")
    dolphin_task = generate_with_ollama("dolphin", TASK["prompt"], dolphin_vis)
    
    # Wait for both to complete
    qwen_response, dolphin_response = await asyncio.gather(qwen_task, dolphin_task)
    
    print(f"\n{Fore.GREEN}{'='*70}")
    print(f"{Fore.GREEN}✅ Both models completed!")
    print(f"{Fore.GREEN}{'='*70}\n")
    
    # Process the responses
    ide = CollaborativeIDE()
    
    qwen_files = ide.extract_files(qwen_response) if qwen_response else {}
    dolphin_files = ide.extract_files(dolphin_response) if dolphin_response else {}
    
    print(f"{Fore.CYAN}📊 Generated files:")
    print(f"  🤖 Qwen: {len(qwen_files)} files")
    for fname in qwen_files:
        print(f"    📄 {fname}")
    print(f"  🐬 Dolphin: {len(dolphin_files)} files")
    for fname in dolphin_files:
        print(f"    📄 {fname}")
    
    if qwen_files or dolphin_files:
        # Merge and save
        print(f"\n{Fore.YELLOW}🔄 Merging contributions...")
        merged_files = ide.merge_code(qwen_files, dolphin_files)
        
        print(f"\n{Fore.YELLOW}💾 Saving website...")
        output_dir = ide.save_website(merged_files)
        
        if output_dir:
            print(f"\n{Fore.GREEN}{'='*70}")
            print(f"{Fore.GREEN}🎉 WEBSITE COMPLETE!")
            print(f"{Fore.GREEN}{'='*70}")
            print(f"\n{Fore.YELLOW}📁 Output: {output_dir}")
            print(f"\n{Fore.CYAN}📖 To view:")
            print(f"   Open {output_dir}/index.html in your browser")
            print(f"{Fore.GREEN}{'='*70}\n")
    else:
        print(f"\n{Fore.RED}❌ No code generated. Check your model names in MODEL_CONFIGS.")

# ─── ENTRY POINT ─────────────────────────────────────────────────────────

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print(f"\n{Fore.YELLOW}👋 Session interrupted by user")
    except Exception as e:
        print(f"\n{Fore.RED}❌ Error: {e}")
        import traceback
        traceback.print_exc()