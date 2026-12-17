# Identidade do produto para casar o histórico entre dias sem misturar marcas nem lojas.  # papel deste arquivo no programa
"""Casa o mesmo produto entre dias pela estrutura tipo, marca e medida.  # explicação geral da identidade
O nome lido do folheto muda de um dia para outro: palavra grudada pelo  # nome muda entre folhetos
leitor, erro de uma letra, descrição a mais ou a menos, ordem trocada.  # variações do nome lido
Aqui o nome vira um conjunto de palavras de identidade (tipo e marca)  # nome vira palavras de identidade
mais as medidas, e dois nomes só casam quando são o mesmo tipo, da  # casamento exige mesmo tipo e marca
mesma marca e da mesma medida. Filé de peito nunca casa com peito, e  # filé de peito nunca casa com peito
linguiça só casa dentro da mesma marca.  # linguiça só dentro da mesma marca
"""  # fim da explicação geral da identidade
import re  # padrões de texto para achar medidas no nome
import unicodedata  # tira acento das palavras para comparar
# Palavras que não mudam o produto: ligação, embalagem e conservação.  # palavras descartáveis do nome
DESCARTAVEIS = set("de da do das dos e ou com para a o em no na nos nas ao aos app meuassai noappmeuassai tipos tipo sabores sabor pacote pote frasco bandeja caixa lata bisnaga vidro garrafa sache pouch tp zip iqf cinta tradicional premium especial selecionado selecionada qualidade congelado congelada congelados congeladas resfriado resfriada resfriados resfriadas bovino bovina bovinos bovinas fresco fresca cremoso cremosa natural descartavel descartaveis varios varias variossabores variostipos variasfragrancias fragrancia fragrancias pacotecom frascocom latacom pouchcom vidrocom bandejacom caixacom tpcom oferta promocao maximo minimo cliente cartao valido validoparaate ate pc unidade unidades rolo rolos super".split())  # conjunto das palavras descartáveis
# Marcas conhecidas: marca diferente nunca casa, nem com o mesmo tipo.  # marcas conhecidas do casamento
MARCAS = set("tarantella coamo claybom sebella imperador itaiquara floriani adria quaker nescafe leao chamatte garoto oliveira giovanna phebo cotonela lucky torcida coqueiro salsaretti barilla pomarola notmilk toddynho aurora pamplona sadia seara perdigao rezende friboi reserva copacol lar itabom bordon bulnez grano assai chef cancao frooty colgate listerine plax doriana qualy vigor nestle piracanjuba tourinho tirolez chandelle jundia zarbo bauducco toddy mabel rancheiro marilan pullman huggies personal monange zulu bonare fugini quero ducoco snob minalba itambe ninho marajoara campo belo gallo ole cordoba pescador florestal vibe amstel imperio antarctica coca cola fanta guarana qullo menina chamatte yoki terrinha daterinha camil tio joao namorado albaruska carolina lactea italac".split())  # conjunto das marcas conhecidas
# Palavras de tipo forte: nome com dois tipos é leitura misturada de dois itens.  # tipos fortes do nome
TIPOS_PALAVRA = set("agua detergente desinfetante amaciante alcool arroz feijao acucar cafe leite queijo presunto requeijao iogurte margarina manteiga brocolis batata carne costela empanado lasanha pizza pao suco sorvete uva azeitona alho alface cereja bacon mandioca melancia tilapia ovo fralda sabonete shampoo papel guardanapo toalha cerveja refrigerante energetico atum sardinha molho maionese ketchup mostarda vinagre azeite oleo farinha macarrao biscoito wafer cookies rosquinha achocolatado aveia granola sal milho ervilha palmito linguica toscana calabresa salsicha mortadela hamburguer steak nuggets frango peito coxa sobrecoxa sassami acem paleta patinho coxao lagarto musculo contrafile picanha alcatra fraldinha maminha cupim lombo bisteca costelinha pernil peixe polaca camarao abobora cebola tomate cenoura beterraba chuchu berinjela pimentao morango maca banana laranja mamao abacaxi melao pera kiwi manga goiaba maracuja limao racao removedor ervilha extrato palmito vinagre maionese haste sabonete".split())  # conjunto das palavras de tipo forte
# Tipos genéricos que podem aparecer a mais sem virar outro produto.  # tipos genéricos tolerados a mais
TIPOS_GENERICOS = set("biscoito carne frango leite queijo suco massa pao molho peixe".split())  # conjunto dos tipos genéricos
# Subtipos que separam produtos: wafer não é cookies, dianteiro não é traseiro.  # subtipos que separam produtos
SUBTIPOS = set("wafer cookies recheado amanteigado rosquinha maizena creamcracker teens temperada temperado fatiada fatiado dianteiro traseiro integral desnatado semidesnatado branco branca vermelho vermelha preto preta carioca fradinho niagara japonesa cabotia light diet zero lactose quadrada ripa inteiro inteira picado picada ralado ralada desfiada desfiado cozido cozida salgada salgado".split())  # conjunto dos subtipos separadores
# Vocabulário para separar palavra grudada e corrigir erro de uma letra do leitor.  # vocabulário do leitor de folheto
VOCABULARIO = set("acem paleta osso reserva coxa sobrecoxa frango copacol sadia seara lar aurora friboi peito file linguica toscana calabresa arroz feijao acucar cafe leite queijo presunto requeijao iogurte margarina manteiga doriana vigor nestle colgate creme dental escova enxaguante bucal plax listerine brocolis grano assai chef batata palito palha cancao carne moida costela suina barbecue empanado passarinho grao bico acai frooty lasanha pizza pao alho santa massa forma mucarela tres marias parmesao ralado teixeira peixe salgado zarbo polaca desfiada cozido capa gordura suco uva vidro sorvete jundia sobremesa chocolate chandelle branca niagara sem semente azeitona verde caroco granel alface crespa cereja importada bacon pamplona jerked beef dianteiro traseiro sassami filezinho meio asa mandioca melancia baby tilapia antisseptico cool mint ativado carvao luminous white zig zag leite condensado semidesnatado piracanjuba pastel quadrada rolo omo lavagem perfeita agua sanitaria pinho sol limao lavanda detergente sabao pedra liquido po amaciante desinfetante shampoo sabonete desodorante alcool flexivel flexivei haste papel higienico guardanapo toalha fralda huggies cerveja imperio long neck lata coca cola refrigerante guarana energetico vibe atum sardinha molho tomate maionese ketchup mostarda vinagre azeite oleo soja girassol farinha trigo lactea macarrao espaguete parafuso biscoito bolacha wafer cookies rosquinha achocolatado nescau toddy aveia granola cristal refinado mascavo sal grosso milho pipoca ervilha seleta preta palmito cogumelo inteiro coxinha tulipa bovina patinho coxao mole duro lagarto musculo contrafile picanha alcatra fraldinha maminha cupim charque suino lombo bisteca costelinha pernil paio mortadela salsicha hamburguer steak nuggets prato minas frescal cremoso grego fermentado yakult nectar refresco tang mineral gas coco taiti abobora japonesa italiana doce inglesa cebola tomate cenoura beterraba chuchu abobrinha berinjela pimentao roxa morango maca banana laranja mamao abacaxi melao pera kiwi manga goiaba maracuja ovo branco vermelho caipira duzia racao cachorro gato pet bulnez bauducco mabel rancheiro pullman personal monange zulu bonare fugini quero ducoco snob minalba itambe ninho marajoara campo belo gallo ole cordoba pescador florestal amstel antarctica fanta qullo menina albaruska agulhinha carvao vegetal removedor perfumado fralda descartavel haste flexivel folha dupla coco ralado leite zero lactose toalha papel abobora cabotia carvao bulnez ovo branco grande cinta extra".split())  # conjunto do vocabulário conhecido
# Tipos de produto em frase, do mais específico para o mais genérico, para separar produto e marca.  # frases de tipo de produto
TIPOS_FRASE = ["acem ou paleta sem osso", "acem sem osso", "file de coxas sobrecoxas", "file de peito de frango", "file de peito", "peito de frango sem osso", "peito de frango", "coxas e sobrecoxas de frango", "coxas sobrecoxas", "coxas e sobrecoxas", "coxa de frango", "coxa frango", "frango a passarinho", "meio da asa", "empanado de frango", "empanado frango", "steak frango", "file de tilapia", "jerked beef dianteiro", "jerked beef traseiro", "jerked beef", "carne moida", "hamburguer bovino", "costela suina barbecue", "costela suina", "costela quadrada", "lombo suino", "bisteca suina", "linguica toscana", "linguica calabresa", "ovo branco", "ovos brancos", "arroz branco", "arroz integral", "arroz parboilizado", "feijao carioca", "feijao preto", "feijao fradinho", "acucar refinado", "acucar cristal", "acucar mascavo", "oleo de girassol", "oleo de soja", "farinha lactea", "farinha de trigo", "farinha de mandioca", "leite condensado", "leite de coco", "leite em po", "leite zero lactose", "leite integral", "leite desnatado", "leite semidesnatado", "queijo mucarela", "queijo parmesao", "molho de tomate", "azeitonas verdes sem caroco", "azeitona verde", "batata palha", "batata palito", "biscoito de polvilho", "pao de forma", "pao de alho", "pao de queijo", "pao alho", "pao queijo", "suco de uva", "suco integral", "agua de coco", "agua sanitaria", "agua mineral", "sabonete liquido", "creme dental", "papel higienico", "toalha de papel", "lava roupas liquido", "lava roupas", "grao de bico", "massa para lasanha", "massa para pastel", "massa lasanha", "massa pastel", "creme de leite", "doce de leite", "coco ralado", "alho granel", "alface crespa", "cereja importada", "melancia baby", "uva branca", "uva niagara", "acai", "alho", "arroz", "feijao", "acucar", "cafe", "leite", "manteiga", "margarina", "requeijao", "iogurte", "presunto", "atum", "sardinha", "maionese", "ketchup", "mostarda", "vinagre", "sal", "azeite", "oleo", "farinha", "macarrao", "biscoito", "rosquinha", "cookies", "wafer", "torrada", "achocolatado", "suco", "agua", "vinho", "espumante", "energetico", "sabonete", "shampoo", "desodorante", "escova", "detergente", "desinfetante", "amaciante", "alcool", "guardanapo", "fralda", "lasanha", "pizza", "sassami", "tilapia", "brocolis", "mandioca", "melancia", "abobora", "carvao", "ovo", "pera", "uva", "kiwi", "bacon", "polaca", "picanha", "contrafilé", "contrafile", "fraldinha", "coxao mole", "coxao duro"]  # lista das frases de tipo
def sem_acento(texto):  # tira o acento e baixa a caixa do texto
    return "".join(letra for letra in unicodedata.normalize("NFKD", texto or "") if not unicodedata.combining(letra)).lower()  # texto sem acento em minúsculas
def singular(palavra):  # tira o plural simples da palavra
    if len(palavra) > 3 and palavra.endswith("oes"):  # plural terminado em ões vira ão
        return palavra[:-3] + "ao"  # devolve a palavra no singular
    if len(palavra) > 3 and palavra.endswith("s") and not palavra.endswith("ss"):  # plural simples terminado em s
        return palavra[:-1]  # devolve a palavra sem o s final
    return palavra  # palavra já está no singular
def separar_grudada(palavra):  # separa palavra grudada pelo leitor quando ela se parte em palavras conhecidas
    conhecidas = VOCABULARIO | DESCARTAVEIS | MARCAS | TIPOS_PALAVRA | SUBTIPOS  # palavras que podem ser pedaço da grudada
    if palavra in conhecidas or len(palavra) < 6:  # palavra conhecida ou curta não se separa
        return [palavra]  # devolve a palavra como está
    tamanho = len(palavra)  # tamanho da palavra grudada
    melhor = [None] * (tamanho + 1)  # melhor separação até cada posição da palavra
    melhor[0] = []  # começo da palavra sem pedaço nenhum
    for inicio in range(tamanho):  # passa por cada posição de começo de pedaço
        if melhor[inicio] is None:  # posição sem separação válida até aqui
            continue  # pula para a próxima posição
        for fim in range(inicio + 2, tamanho + 1):  # testa pedaços de dois caracteres para cima
            pedaco = palavra[inicio:fim]  # pedaço candidato da palavra grudada
            if pedaco in conhecidas or singular(pedaco) in conhecidas:  # pedaço é palavra conhecida
                if melhor[fim] is None or len(melhor[inicio]) + 1 < len(melhor[fim]):  # separação com menos pedaços vence
                    melhor[fim] = melhor[inicio] + [pedaco]  # guarda a melhor separação até aqui
    if melhor[tamanho] and len(melhor[tamanho]) >= 2:  # palavra se partiu inteira em palavras conhecidas
        return melhor[tamanho]  # devolve os pedaços separados
    return [palavra]  # não separou, devolve a palavra inteira
def corrigir_erro(palavra):  # corrige erro de uma letra do leitor quando há uma única palavra conhecida perto
    conhecidas = VOCABULARIO | MARCAS  # palavras que a correção pode alcançar
    if palavra in conhecidas or len(palavra) < 5 or not palavra.isalpha():  # palavra conhecida ou curta não se corrige
        return palavra  # devolve a palavra como está
    candidatas = []  # palavras conhecidas a uma letra de distância
    for conhecida in conhecidas:  # passa pelas palavras conhecidas
        if abs(len(conhecida) - len(palavra)) > 1:  # tamanho muito diferente não é erro de uma letra
            continue  # pula para a próxima palavra conhecida
        if len(conhecida) == len(palavra):  # mesmo tamanho, conta letras trocadas
            if sum(1 for a, b in zip(conhecida, palavra) if a != b) == 1:  # só uma letra trocada
                candidatas.append(conhecida)  # guarda a candidata de uma letra trocada
        else:  # tamanho difere de uma letra, falta ou sobra uma
            maior, menor = (conhecida, palavra) if len(conhecida) > len(palavra) else (palavra, conhecida)  # maior e menor das duas
            i = j = diferencas = 0  # posições e diferenças entre as palavras
            while i < len(maior) and j < len(menor):  # compara letra a letra das duas
                if maior[i] == menor[j]:  # letras iguais avançam nas duas
                    i += 1  # avança na palavra maior
                    j += 1  # avança na palavra menor
                else:  # letra a mais na palavra maior
                    i += 1  # pula a letra a mais
                    diferencas += 1  # conta a diferença achada
            diferencas += len(maior) - i  # soma o resto da palavra maior
            if diferencas <= 1:  # no máximo uma letra de diferença
                candidatas.append(conhecida)  # guarda a candidata de uma letra de diferença
    return candidatas[0] if len(candidatas) == 1 else palavra  # só corrige quando a candidata é única
def extrair_medidas(texto):  # tira as medidas do nome e padroniza em gramas, mililitros ou unidades
    medidas = set()  # medidas achadas no nome do produto
    def registrar_multiplo(achado):  # registra medida múltipla, como caixa com vários pacotes
        quantidade = int(achado.group(1))  # quantos pacotes vêm na caixa
        valor = float(achado.group(2).replace(",", "."))  # tamanho de cada pacote
        unidade = achado.group(3)  # unidade de cada pacote
        base = int(round(valor * 1000)) if unidade in ("kg", "l") else int(round(valor))  # tamanho em gramas ou mililitros
        medidas.add(f"{quantidade}x{base}{'g' if unidade in ('kg', 'g') else 'ml'}")  # guarda a medida múltipla padronizada
        return " "  # tira a medida do texto do nome
    texto = re.sub(r"(\d+)\s*x\s*(\d+(?:[.,]\d+)?)\s*(kg|g|ml|l)\b", registrar_multiplo, texto)  # acha medidas múltiplas no nome
    def registrar_simples(achado):  # registra medida simples, como pacote de quinhentos gramas
        valor = float(achado.group(1).replace(",", "."))  # valor da medida achada
        unidade = achado.group(2)  # unidade da medida achada
        if unidade == "kg":  # medida em quilos vira gramas
            medidas.add(f"{int(round(valor * 1000))}g")  # guarda a medida em gramas
        elif unidade == "g":  # medida já está em gramas
            medidas.add(f"{int(round(valor))}g")  # guarda a medida em gramas
        elif unidade == "l":  # medida em litros vira mililitros
            medidas.add(f"{int(round(valor * 1000))}ml")  # guarda a medida em mililitros
        elif unidade == "ml":  # medida já está em mililitros
            medidas.add(f"{int(round(valor))}ml")  # guarda a medida em mililitros
        elif unidade == "cm":  # medida em centímetros, como tamanho de ventilador
            medidas.add(f"{int(round(valor))}cm")  # guarda a medida em centímetros
        else:  # medida em unidades ou rolos
            medidas.add(f"{int(valor)}un")  # guarda a medida em unidades
        return " "  # tira a medida do texto do nome
    texto = re.sub(r"(\d+(?:[.,]\d+)?)\s*(kg|g|ml|l|un|unidades|rolos?|cm)\b", registrar_simples, texto)  # acha medidas simples no nome
    return texto, medidas  # devolve o nome sem medidas e as medidas achadas
def palavras_identidade(nome):  # nome vira lista ordenada de palavras de identidade e medidas
    texto = sem_acento(nome)  # nome sem acento em minúsculas
    texto = re.sub(r"\b0u\b", " ou ", texto).replace("ikg", "1kg").replace("bande3a", "bandeja").replace("comskg", "com 5kg")  # corrige trocas conhecidas do leitor
    texto, medidas = extrair_medidas(texto)  # separa as medidas do nome
    texto = re.sub(r"[^a-z0-9]+", " ", texto)  # pontuação vira espaço entre palavras
    palavras = []  # palavras de identidade na ordem do nome
    for bruta in texto.split():  # passa por cada palavra bruta do nome
        if bruta.isdigit():  # número solto no nome pode ser quantidade
            if int(bruta) >= 4:  # quantidade de quatro para cima conta como unidade
                medidas.add(f"{int(bruta)}un")  # guarda o número solto como unidades
            continue  # número solto não vira palavra de identidade
        grudado = re.match(r"^([a-z]+)(\d+)$", bruta)  # número grudado no fim da palavra, como bandeja com sessenta
        if grudado:  # palavra termina com número grudado
            bruta = grudado.group(1)  # palavra sem o número grudado
            if int(grudado.group(2)) >= 4:  # quantidade de quatro para cima conta como unidade
                medidas.add(f"{int(grudado.group(2))}un")  # guarda o número grudado como unidades
        bruta = bruta.replace("0", "o").replace("4", "a") if any(letra.isalpha() for letra in bruta) else bruta  # dígito no meio de palavra é erro do leitor
        for pedaco in separar_grudada(bruta):  # separa palavra grudada pelo leitor
            pedaco = singular(corrigir_erro(pedaco))  # corrige erro de uma letra e tira o plural
            if pedaco in DESCARTAVEIS or singular(pedaco) in {singular(d) for d in DESCARTAVEIS} or len(pedaco) < 2:  # palavra descartável não identifica o produto
                continue  # pula a palavra descartável
            if pedaco not in palavras:  # palavra repetida entra uma vez só
                palavras.append(pedaco)  # guarda a palavra de identidade
    return palavras, medidas  # devolve palavras ordenadas e medidas do nome
_cache = {}  # palavras guardadas por nome, para não recalcular a cada comparação
def identidade(nome):  # identidade do nome com memória, para o casamento ser rápido
    if nome not in _cache:  # nome ainda não calculado neste processo
        palavras, medidas = palavras_identidade(nome)  # calcula palavras e medidas do nome
        _cache[nome] = (set(palavras), medidas)  # guarda a identidade calculada
    return _cache[nome]  # devolve a identidade guardada do nome
def chave_identidade(nome):  # chave estável do tipo, da marca e da medida do produto
    palavras, medidas = identidade(nome)  # palavras e medidas que identificam o produto
    return " ".join(sorted(palavras)) + ("|" + ",".join(sorted(medidas)) if medidas else "")  # chave com palavras e medidas ordenadas
def conflito(nome_a, nome_b):  # diz se dois nomes são produtos diferentes que nunca podem casar
    a, medidas_a = identidade(nome_a)  # identidade do primeiro nome
    b, medidas_b = identidade(nome_b)  # identidade do segundo nome
    if medidas_a and medidas_b and medidas_a != medidas_b:  # medida diferente é outro tamanho de produto
        return True  # tamanhos diferentes nunca casam
    if "peito" in a | b and ("file" in a) != ("file" in b):  # filé de peito de um lado só
        return True  # filé de peito nunca casa com peito
    marcas_a, marcas_b = a & MARCAS, b & MARCAS  # marcas de cada nome
    if marcas_a and marcas_b and marcas_a != marcas_b:  # marcas diferentes dos dois lados
        return True  # marca diferente nunca casa
    if ("linguica" in a | b) or ("toscana" in a | b):  # linguiça exige a mesma marca dos dois lados
        if not marcas_a or marcas_a != marcas_b:  # linguiça sem marca igual não casa
            return True  # linguiça só casa dentro da mesma marca
    if "osso" in a and "osso" in b and ("sem" in a) != ("sem" in b):  # sem osso de um lado e com osso do outro
        return True  # sem osso nunca casa com com osso
    if ("temperada" in a or "temperado" in a) != ("temperada" in b or "temperado" in b):  # temperado de um lado só muda o produto
        return True  # carne temperada nunca casa com carne sem tempero
    subtipos_a, subtipos_b = a & SUBTIPOS, b & SUBTIPOS  # subtipos de cada nome
    if subtipos_a and subtipos_b and not (subtipos_a & subtipos_b):  # subtipos sem nenhum em comum
        return True  # subtipo diferente nunca casa
    tipos_a, tipos_b = a & TIPOS_PALAVRA, b & TIPOS_PALAVRA  # tipos fortes de cada nome
    extras = ((tipos_a - tipos_b) | (tipos_b - tipos_a)) - TIPOS_GENERICOS  # tipo forte a mais de um lado só
    if extras and tipos_a and tipos_b:  # nome com tipo forte a mais é leitura de outro item junto
        return True  # leitura misturada de dois itens não casa
    return False  # nenhum conflito entre os dois nomes
def pode_casar(nome_a, nome_b):  # decide se dois nomes são o mesmo tipo e a mesma marca, com a nota do casamento
    a, medidas_a = identidade(nome_a)  # identidade do primeiro nome
    b, medidas_b = identidade(nome_b)  # identidade do segundo nome
    if not a or not b:  # nome sem palavra de identidade não casa
        return False, 0.0  # devolve que não casa e nota zero
    if conflito(nome_a, nome_b):  # produto diferente nunca casa
        return False, 0.0  # devolve que não casa e nota zero
    comuns = a & b  # palavras de identidade em comum
    if a == b:  # identidade igual casa sempre
        return True, 2.0  # devolve casamento com nota máxima
    contencao = len(comuns) / min(len(a), len(b))  # quanto do nome menor está dentro do maior
    jaccard = len(comuns) / len(a | b)  # quanto os dois nomes se parecem no conjunto
    conhecidos = comuns & (VOCABULARIO | MARCAS | TIPOS_PALAVRA)  # palavras em comum conhecidas
    if len(comuns) >= 2 and conhecidos and contencao >= 0.8 and jaccard >= 0.4:  # quase tudo do menor dentro do maior
        return True, contencao + jaccard  # devolve casamento com a nota dele
    if min(len(a), len(b)) == 1 and (conhecidos - MARCAS) and jaccard >= 0.5 and bool(medidas_a) == bool(medidas_b):  # produto de uma palavra conhecida dentro do outro, com medida dos dois lados ou de nenhum
        return True, contencao + jaccard  # devolve casamento com a nota dele
    return False, contencao + jaccard  # parecido pouco não casa, para não misturar produto
def agrupar_nomes(nomes):  # agrupa nomes que são o mesmo tipo e a mesma marca, sem ponte entre produtos diferentes
    indice = {}  # palavra de identidade para os nomes que a têm
    for nome in nomes:  # passa por cada nome a agrupar
        for palavra in identidade(nome)[0]:  # passa pelas palavras de identidade do nome
            indice.setdefault(palavra, []).append(nome)  # nome entra no índice da palavra
    pares = set()  # pares de nomes que compartilham alguma palavra
    for lista in indice.values():  # passa pelos nomes de cada palavra
        for i, nome_a in enumerate(lista):  # passa pelos nomes da palavra
            for nome_b in lista[i + 1:]:  # combina com os nomes seguintes da palavra
                pares.add((nome_a, nome_b) if nome_a < nome_b else (nome_b, nome_a))  # guarda o par uma vez só
    ligacoes = []  # casamentos aprovados com a nota de cada um
    for nome_a, nome_b in pares:  # passa pelos pares candidatos a casamento
        casa, nota = pode_casar(nome_a, nome_b)  # testa se os dois nomes casam
        if casa:  # casamento aprovado entre os dois nomes
            ligacoes.append((nota, nome_a, nome_b))  # guarda a ligação com a nota
    marcas_candidatas = {}  # marcas dos candidatos de cada nome sem marca
    subtipos_candidatos = {}  # subtipos dos candidatos de cada nome sem subtipo
    for nota, nome_a, nome_b in ligacoes:  # passa pelas ligações aprovadas
        for nome, outro in ((nome_a, nome_b), (nome_b, nome_a)):  # olha a ligação dos dois lados
            if not (identidade(nome)[0] & MARCAS):  # nome sem marca conhecida
                marcas_candidatas.setdefault(nome, set()).update(identidade(outro)[0] & MARCAS)  # guarda a marca do candidato
            if not (identidade(nome)[0] & SUBTIPOS):  # nome sem subtipo conhecido
                subtipos_candidatos.setdefault(nome, set()).update(identidade(outro)[0] & SUBTIPOS)  # guarda o subtipo do candidato
    ambiguos = {nome for nome, marcas in marcas_candidatas.items() if len(marcas) > 1}  # nome sem marca casando com duas marcas
    ambiguos |= {nome for nome, subtipos in subtipos_candidatos.items() if len(subtipos) > 1}  # nome sem subtipo casando com dois subtipos
    ligacoes = [ligacao for ligacao in ligacoes if ligacao[1] not in ambiguos and ligacao[2] not in ambiguos]  # ligação ambígua sai, para não escolher marca no chute
    ligacoes.sort(reverse=True)  # ligação mais forte primeiro, para a ponte fraca não vencer
    grupos = [[nome] for nome in nomes]  # cada nome começa no grupo dele
    dono = {nome: grupo for grupo in grupos for nome in grupo}  # grupo atual de cada nome
    for nota, nome_a, nome_b in ligacoes:  # passa pelas ligações da mais forte para a mais fraca
        grupo_a, grupo_b = dono[nome_a], dono[nome_b]  # grupos atuais dos dois nomes
        if grupo_a is grupo_b:  # nomes já estão no mesmo grupo
            continue  # pula a ligação repetida
        if any(conflito(x, y) for x in grupo_a for y in grupo_b):  # algum nome de um grupo conflita com o outro
            continue  # não junta grupos com produto diferente dentro
        grupo_a.extend(grupo_b)  # junta os dois grupos no primeiro
        for nome in grupo_b:  # passa pelos nomes do grupo juntado
            dono[nome] = grupo_a  # nome passa a pertencer ao grupo juntado
        grupos.remove(grupo_b)  # grupo juntado sai da lista de grupos
    return grupos  # devolve os grupos de mesmo tipo e mesma marca
def nome_mais_limpo(nomes_com_dia):  # escolhe o nome mais limpo do grupo para mostrar na tela
    def nota(item):  # nota de limpeza de um nome do grupo
        nome, ultimo_dia = item  # nome e último dia em que ele apareceu
        palavras, medidas = identidade(nome)  # palavras e medidas do nome
        desconhecidas = [p for p in palavras if p not in VOCABULARIO and p not in MARCAS and p not in TIPOS_PALAVRA]  # palavras estranhas do nome lido
        return (len(desconhecidas) * 3 + len(palavras) - (1 if medidas else 0), len(nome), tuple(-int(parte) for parte in ultimo_dia.split("-")))  # menos estranha e mais curta vence, desempata pelo dia mais recente
    return min(nomes_com_dia, key=nota)[0]  # devolve o nome mais limpo do grupo
def separar_tipo_marca(nome):  # separa o nome em produto (tipo) e marca, para a tabela e para a tela
    texto = sem_acento(nome)  # nome sem acento em minúsculas para achar o tipo
    texto = re.sub(r"[^a-z0-9]+", " ", texto).strip()  # pontuação vira espaço no nome
    for tipo in sorted(TIPOS_FRASE, key=len, reverse=True):  # passa pelos tipos do mais específico para o genérico
        tipo_norm = sem_acento(tipo)  # tipo sem acento para comparar com o nome
        if texto == tipo_norm or texto.startswith(tipo_norm + " "):  # nome começa com este tipo de produto
            resto = texto[len(tipo_norm):].strip()  # resto do nome depois do tipo
            resto, medidas = extrair_medidas(resto)  # tira a medida do resto do nome
            marca_palavras = [p for p in resto.split() if p not in DESCARTAVEIS and not p.isdigit()]  # palavras da marca sem descartável nem número
            pedacos = nome.split()  # pedaços do nome original, com acento e caixa dele
            quantas = len(tipo_norm.split())  # quantas palavras o tipo de produto tem
            usadas = 0  # palavras do nome já usadas pelo tipo
            corte = 0  # pedaço do nome onde o tipo termina
            for pedaco in pedacos:  # passa pelos pedaços do nome original
                usadas += len(re.sub(r"[^a-z0-9]+", " ", sem_acento(pedaco)).split())  # palavras deste pedaço do nome
                corte += 1  # avança um pedaço no nome original
                if usadas >= quantas:  # tipo de produto já cobriu suas palavras
                    break  # para no pedaço onde o tipo termina
            produto = " ".join(pedacos[:corte]).strip(" ,")  # produto como está escrito no nome original
            marca = " ".join(pedaco.strip(" ,") for pedaco in pedacos[corte:] if sem_acento(pedaco).strip(" ,") in marca_palavras)  # marca como está escrita no nome original
            return produto, marca  # devolve produto e marca separados
    sem_medida, medidas = extrair_medidas(texto)  # nome sem a medida, quando o tipo não é conhecido
    produto = " ".join(sem_medida.split()).capitalize()  # produto é o nome inteiro sem medida
    return produto, ""  # sem tipo conhecido, a marca fica vazia e honesta
