import glob, os, jinja2

env = jinja2.Environment(loader=jinja2.FileSystemLoader("templates"))
for f in sorted(glob.glob("templates/*.html")):
    name = os.path.basename(f)
    try:
        env.get_template(name)
        print("OK   ", name)
    except jinja2.TemplateSyntaxError as e:
        print("ERROR", name, "line", e.lineno, "-", e.message)