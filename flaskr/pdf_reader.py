import pymupdf  # imports the pymupdf library


def reader(path_in: str) -> list[dict]:
    # path_in = "\\\\Serverspring02\\PythonDB\\utilities\\pdf_reader\\in_reader\\ODP.pdf"
    doc = pymupdf.open(path_in)  # open a document
    list_val = list()
    for page in doc:  # iterate the document pages
        text = page.get_text()  # .encode("utf8")  # get plain text encoded as UTF-8
        list_val.append(text)
    list_dati = list()
    dati = {"Matricola": "", "Articolo": ""}
    for pagina in list_val:
        lista_parole_pagina = pagina.split("\n")
        for parola in range(len(lista_parole_pagina)):
            if (len(lista_parole_pagina[parola]) == 6) and lista_parole_pagina[parola].isnumeric() and (lista_parole_pagina[parola-1] == "Matricola"):
                dati["Matricola"] = lista_parole_pagina[parola]
            elif ((len(lista_parole_pagina[parola]) == 9) or (len(lista_parole_pagina[parola]) == 10)) and (lista_parole_pagina[parola-1] == "Articolo"):
                dati["Articolo"] = lista_parole_pagina[parola]
        list_dati.append(dati)
        dati = {"Matricola": "", "Articolo": ""}
    return list_dati
