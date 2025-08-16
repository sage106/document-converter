import os
import logging
from flask import Flask, request, send_file, render_template, after_this_request, redirect, url_for
from werkzeug.utils import secure_filename
import fitz  # PyMuPDF
from docx import Document
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import inch
from textwrap import wrap
import pypandoc

# Flask setup
app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Folders
UPLOAD_FOLDER = 'uploads'
CONVERTED_FOLDER = 'converted'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(CONVERTED_FOLDER, exist_ok=True)

# Logging
logging.basicConfig(level=logging.INFO)

# Supported formats
ALLOWED_EXTENSIONS = {'pdf', 'docx', 'txt', 'odt', 'rtf', 'md', 'html', 'htm', 'epub'}
OUTPUT_FORMATS = {'txt', 'pdf', 'docx', 'odt', 'rtf', 'md', 'html', 'epub'}

# Check if file is allowed
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# Extract text from input file
def extract_text(path, ext):
    ext = ext.lower()
    if ext == 'pdf':
        doc = fitz.open(path)
        return "\n".join(page.get_text() for page in doc)
    elif ext == 'docx':
        doc = Document(path)
        return '\n'.join(p.text for p in doc.paragraphs)
    elif ext == 'txt':
        with open(path, 'r', encoding='utf-8') as f:
            return f.read()
    else:
        return "File format not fully supported for editing"

# Save text to output file format
def save_as_format(text, out_path, fmt):
    fmt = fmt.lower()
    if fmt == 'txt':
        with open(out_path, 'w', encoding='utf-8') as f:
            f.write(text)
    elif fmt == 'pdf':
        c = canvas.Canvas(out_path, pagesize=A4)
        width, height = A4
        y = height - inch
        for line in text.splitlines():
            for wrapped_line in wrap(line, 100):
                c.drawString(1 * inch, y, wrapped_line)
                y -= 15
                if y < inch:
                    c.showPage()
                    y = height - inch
        c.save()
    else:
        # For other formats, save as text for now
        with open(out_path, 'w', encoding='utf-8') as f:
            f.write(text)

# Test route
@app.route("/test")
def test():
    return "Flask is working!"

# Main route
@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "GET":
        return render_template("index.html", formats=sorted(OUTPUT_FORMATS))
    
    if request.method == "POST":
        # Check which button was clicked
        action = request.form.get('action', '')
        
        # Get the uploaded file
        if 'file' not in request.files:
            return render_template("index.html", formats=sorted(OUTPUT_FORMATS), error="No file uploaded")
        
        uploaded_file = request.files['file']
        if uploaded_file.filename == '':
            return render_template("index.html", formats=sorted(OUTPUT_FORMATS), error="No file selected")
        
        if not allowed_file(uploaded_file.filename):
            return render_template("index.html", formats=sorted(OUTPUT_FORMATS), error="Invalid file format")
        
        # Process based on action
                # Process based on action
        if action == 'edit':
            try:
                # Save and extract text for editing
                filename = secure_filename(uploaded_file.filename)
                original_name = filename.rsplit('.', 1)[0]
                ext = filename.rsplit('.', 1)[1].lower()
                
                input_path = os.path.join(UPLOAD_FOLDER, filename)
                uploaded_file.save(input_path)
                
                # Extract text
                text = extract_text(input_path, ext)
                
                # Clean up
                os.remove(input_path)
                
                return render_template("editor.html", 
                                     text=text, 
                                     filename=original_name,
                                     formats=sorted(OUTPUT_FORMATS))
                                     
            except Exception as e:
                return render_template("index.html", 
                                     formats=sorted(OUTPUT_FORMATS), 
                                     error=f"Error processing file: {str(e)}")
        
        elif action == 'convert':
            output_format = request.form.get('output_format', '').lower()
            
            if not output_format or output_format not in OUTPUT_FORMATS:
                return render_template("index.html", 
                                     formats=sorted(OUTPUT_FORMATS), 
                                     error="Please select an output format")
            
            try:
                # Save and convert file
                filename = secure_filename(uploaded_file.filename)
                original_name = filename.rsplit('.', 1)[0]
                ext = filename.rsplit('.', 1)[1].lower()
                
                input_filename = f"{original_name}.{ext}"
                output_filename = f"{original_name}.{output_format}"
                
                input_path = os.path.join(UPLOAD_FOLDER, input_filename)
                output_path = os.path.join(CONVERTED_FOLDER, output_filename)
                
                # Save file
                uploaded_file.save(input_path)
                
                # Extract and convert
                text = extract_text(input_path, ext)
                save_as_format(text, output_path, output_format)
                
                # Clean up input file
                os.remove(input_path)
                
                return render_template("index.html", 
                                     formats=sorted(OUTPUT_FORMATS), 
                                     success="Conversion successful!", 
                                     download_link=f"/download/{output_filename}")
                                     
            except Exception as e:
                return render_template("index.html", 
                                     formats=sorted(OUTPUT_FORMATS), 
                                     error=f"Error during conversion: {str(e)}")
        
        else:
            return render_template("index.html", 
                                 formats=sorted(OUTPUT_FORMATS), 
                                 error="Invalid action")

@app.route("/download/<filename>")
def download_file(filename):
    try:
        path = os.path.join(CONVERTED_FOLDER, filename)
        return send_file(path, as_attachment=True, download_name=filename)
    except Exception as e:
        return f"Error downloading file: {str(e)}", 404

@app.route("/save_edited", methods=["POST"])
def save_edited():
    edited_text = request.form.get('edited_text', '')
    output_format = request.form.get('output_format', '').lower()
    filename = request.form.get('filename', 'edited_document')
    
    if not edited_text:
        return render_template("editor.html", 
                             text=edited_text,
                             filename=filename,
                             formats=sorted(OUTPUT_FORMATS),
                             error="No text to save")
    
    if output_format not in OUTPUT_FORMATS:
        return render_template("editor.html", 
                             text=edited_text,
                             filename=filename,
                             formats=sorted(OUTPUT_FORMATS),
                             error="Invalid output format")
    
    try:
        output_filename = f"{filename}_edited.{output_format}"
        output_path = os.path.join(CONVERTED_FOLDER, output_filename)
        
        # Save the edited text
        save_as_format(edited_text, output_path, output_format)
        
        return render_template("editor.html", 
                             text=edited_text,
                             filename=filename,
                             formats=sorted(OUTPUT_FORMATS),
                             success="File saved successfully!",
                             download_link=f"/download/{output_filename}")
                             
    except Exception as e:
        return render_template("editor.html", 
                             text=edited_text,
                             filename=filename,
                             formats=sorted(OUTPUT_FORMATS),
                             error=f"Error saving file: {str(e)}")

# Run app
if __name__ == "__main__":
    app.run(debug=True, port=5000)