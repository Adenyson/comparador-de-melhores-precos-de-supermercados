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
DESCARTAVEIS = set("de da do das dos e ou com para a o em no na nos nas ao aos app meuassai noappmeuassai tipos tipo sabores sabor pacote pote frasco bandeja caixa lata bisnaga vidro garrafa sache pouch tp zip iqf cinta tradicional premium especial selecionado selecionada qualidade congelado congelada congelados congeladas resfriado resfriada resfriados resfriadas bovino bovina bovinos bovinas fresco fresca cremoso cremosa natural descartavel descartaveis varios varias variossabores variostipos variasfragrancias fragrancia fragrancias pacotecom frascocom latacom pouchcom vidrocom bandejacom caixacom tpcom oferta promocao maximo minimo cliente cartao valido validoparaate ate pc unidade unidades rolo rolos super preco por quilo kilo peca cada apartir partir limite compra desconto fardo estoque ativada leve pague ref novembro december".split())  # conjunto das palavras descartáveis
# Marcas conhecidas: marca diferente nunca casa, nem com o mesmo tipo.  # marcas conhecidas do casamento
MARCAS = set("tarantella coamo claybom sebella imperador itaiquara floriani adria quaker nescafe leao chamatte garoto oliveira giovanna phebo cotonela lucky torcida coqueiro salsaretti barilla pomarola notmilk toddynho aurora pamplona sadia seara perdigao rezende friboi reserva copacol lar itabom bordon bulnez grano assai chef cancao frooty colgate listerine plax doriana qualy vigor nestle piracanjuba tourinho tirolez chandelle jundia zarbo bauducco toddy mabel rancheiro marilan pullman huggies personal monange zulu bonare fugini quero ducoco snob minalba itambe ninho marajoara campo belo gallo ole cordoba pescador florestal vibe amstel imperio antarctica coca cola fanta guarana qullo menina chamatte yoki terrinha daterinha camil tio joao namorado albaruska carolina lactea italac".split())  # conjunto das marcas conhecidas
# Palavras de tipo forte: nome com dois tipos é leitura misturada de dois itens.  # tipos fortes do nome
TIPOS_PALAVRA = set("agua detergente desinfetante amaciante alcool arroz feijao acucar cafe leite queijo presunto requeijao iogurte margarina manteiga brocolis batata carne costela empanado lasanha pizza pao suco sorvete uva azeitona alho alface cereja bacon mandioca melancia tilapia ovo fralda sabonete shampoo papel guardanapo toalha cerveja refrigerante energetico atum sardinha molho maionese ketchup mostarda vinagre azeite oleo farinha macarrao biscoito wafer cookies rosquinha achocolatado aveia granola sal milho ervilha palmito linguica toscana calabresa salsicha mortadela hamburguer steak nuggets frango peito coxa sobrecoxa sassami acem paleta patinho coxao lagarto musculo contrafile picanha alcatra fraldinha maminha cupim lombo bisteca costelinha pernil peixe polaca camarao abobora cebola tomate cenoura beterraba chuchu berinjela pimentao morango maca banana laranja mamao abacaxi melao pera kiwi manga goiaba maracuja limao racao removedor ervilha extrato palmito vinagre maionese haste sabonete".split())  # conjunto das palavras de tipo forte
MARCAS |= set("andorinha filippo berio santa edwiges edwige kim gim doriana claybom coamo qualy supreme minalba elefante veja always pampers johnson tresemme pantene head shoulders gillette prestobarba airwick sbp cottonbaby personal mili bellavue violetera prato fino saboroso solito tio neco extremo sul kicaldo camil bulnez albaruska rkotima condessa bovmeat rezende pamplona aurora copacol sadia seara perdigao friboi reserva grano listerine bauducco panco santa edwiges casa suica marilan rancheiro nestle nescau toddy itambe frimesa batavo vigor piracanjuba tirolez jundia frooty cancao lar itabom bordon zarbo".split())  # marcas vistas nos folhetos atuais e antigos
# Tipos genéricos que podem aparecer a mais sem virar outro produto.  # tipos genéricos tolerados a mais
TIPOS_GENERICOS = set("biscoito carne frango leite queijo suco massa pao molho peixe bebida creme doce extrato".split())  # conjunto dos tipos genéricos
# Subtipos que separam produtos: wafer não é cookies, dianteiro não é traseiro.  # subtipos que separam produtos
SUBTIPOS = set("wafer cookies recheado amanteigado rosquinha maizena creamcracker teens temperada temperado fatiada fatiado dianteiro traseiro integral desnatado semidesnatado branco branca vermelho vermelha preto preta carioca fradinho niagara japonesa cabotia light diet zero lactose quadrada ripa inteiro inteira picado picada ralado ralada desfiada desfiado cozido cozida salgada salgado".split())  # conjunto dos subtipos separadores
SUBTIPOS |= set("passarinho asa meio niagara crimson barbecue baby luminous christmas bigben paris pari london glitter encanto temperada temperado fatiada fatiado dianteiro traseiro integral desnatado semidesnatado branco branca vermelho vermelha preto preta carioca fradinho niagara japonesa cabotia light diet zero lactose quadrada ripa inteiro inteira picado picada ralado ralada desfiada desfiado cozido cozida salgada salgado sem osso pele".split())  # subtipos que separam produto
SUBTIPOS_FORTES = set("passarinho asa meio niagara crimson barbecue baby luminous dianteiro traseiro integral desnatado semidesnatado carioca preto fradinho wafer cookies rosquinha".split())  # subtipo forte separa mesmo de um lado só
# Vocabulário para separar palavra grudada e corrigir erro de uma letra do leitor.  # vocabulário do leitor de folheto
VOCABULARIO = set("acem paleta osso reserva coxa sobrecoxa frango copacol sadia seara lar aurora friboi peito file linguica toscana calabresa arroz feijao acucar cafe leite queijo presunto requeijao iogurte margarina manteiga doriana vigor nestle colgate creme dental escova enxaguante bucal plax listerine brocolis grano assai chef batata palito palha cancao carne moida costela suina barbecue empanado passarinho grao bico acai frooty lasanha pizza pao alho santa massa forma mucarela tres marias parmesao ralado teixeira peixe salgado zarbo polaca desfiada cozido capa gordura suco uva vidro sorvete jundia sobremesa chocolate chandelle branca niagara sem semente azeitona verde caroco granel alface crespa cereja importada bacon pamplona jerked beef dianteiro traseiro sassami filezinho meio asa mandioca melancia baby tilapia antisseptico cool mint ativado carvao luminous white zig zag leite condensado semidesnatado piracanjuba pastel quadrada rolo omo lavagem perfeita agua sanitaria pinho sol limao lavanda detergente sabao pedra liquido po amaciante desinfetante shampoo sabonete desodorante alcool flexivel flexivei haste papel higienico guardanapo toalha fralda huggies cerveja imperio long neck lata coca cola refrigerante guarana energetico vibe atum sardinha molho tomate maionese ketchup mostarda vinagre azeite oleo soja girassol farinha trigo lactea macarrao espaguete parafuso biscoito bolacha wafer cookies rosquinha achocolatado nescau toddy aveia granola cristal refinado mascavo sal grosso milho pipoca ervilha seleta preta palmito cogumelo inteiro coxinha tulipa bovina patinho coxao mole duro lagarto musculo contrafile picanha alcatra fraldinha maminha cupim charque suino lombo bisteca costelinha pernil paio mortadela salsicha hamburguer steak nuggets prato minas frescal cremoso grego fermentado yakult nectar refresco tang mineral gas coco taiti abobora japonesa italiana doce inglesa cebola tomate cenoura beterraba chuchu abobrinha berinjela pimentao roxa morango maca banana laranja mamao abacaxi melao pera kiwi manga goiaba maracuja ovo branco vermelho caipira duzia racao cachorro gato pet bulnez bauducco mabel rancheiro pullman personal monange zulu bonare fugini quero ducoco snob minalba itambe ninho marajoara campo belo gallo ole cordoba pescador florestal amstel antarctica fanta qullo menina albaruska agulhinha carvao vegetal removedor perfumado fralda descartavel haste flexivel folha dupla coco ralado leite zero lactose toalha papel abobora cabotia carvao bulnez ovo branco grande cinta extra".split())  # conjunto do vocabulário conhecido
VOCABULARIO |= set("passarinho asa meio flocos milho cesta natal espumante sidra taca vinho toalha umedecida desodorante rexona secret herbissimo sabonete albany palmolive shampoo clear harpic desinfetante lava roupas sabao barra ype ace tixan ameixa nacional andorinha azeite extravirgem apresuntado nobre assadeira aluminio descartavel biscoito champagne bombom ferrero rocher caldo maggi galinha ketchup arisco cera incolor poliflor chocolate lacta tablete conjunto faqueiro brinox creme tratamento skala descascado triturado picado desodorizador air wick bom ar click spray facilitador passar roupas passe bem flocao milho coringa garrafa termica invicta hidratante corporal monange inseticida aerossol mortein jarra vidro borossilicato kit alvejante vanish ampola pantene garfo faca strawplast sacola natalina santa edwiges lentilha leave diamond glow mascara tratamento mistura bolo apti multi inseticida sbp odorizador ambientes oleo misto quinta dom pedro pote tampa biopratiko secante abrilhantador finish tempero segredo maggi violetera fatiada racao alimento caes dimba cenoura mandioca melancia brocolis grano requeijao pocos caldas fralda pampers confort antisseptico bucal listerine cool mint presunto cozido pamplona pao forma hot dog kim leite coco bahia bom bisteca suina aurora frimesa margarina doriana qualy coamo claybom extrato tomate elefante arroz prato fino agulhinha tipo feijao carioca solito tio neco sabonete liquido johnson baby shampoo head shoulders condicionador tresemme fralda descartavel pampers absorvente noturno cobertura suave seca always batata palito congelada cancao cereja importada limpador multiuso veja agua mineral gas minalba azeitona verde sem caroco bebida isotonica gatorade cafe cappuccino coracoes capsula pilao soluvel santa clara cesta natal edwiges jerked beef friboi empanado frango aurora refrigerante fanta espumante dolce vita iogurte polpa fruta nestle queijo mussarela davaca requeijao cremoso batavo bacon paleta especial fracionado costela suina rezende carne bovina moida temperada frango passarinho sadia seara meio asa tilapia copacol cancao brocolis grano".split())  # palavras vistas grudadas nos folhetos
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
    for conhecida in sorted(conhecidas, key=len, reverse=True):  # tenta marca ou tipo grudado no começo ou no fim
        if len(conhecida) >= 4 and palavra.endswith(conhecida) and len(palavra) - len(conhecida) >= 3:  # marca conhecida grudada no fim
            return [palavra[:-len(conhecida)], conhecida]  # separa o começo da marca grudada
        if len(conhecida) >= 4 and palavra.startswith(conhecida) and len(palavra) - len(conhecida) >= 3:  # tipo conhecido grudado no começo
            return [conhecida, palavra[len(conhecida):]]  # separa o tipo do resto grudado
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
    texto = limpar_instrucoes(nome) if "limpar_instrucoes" in globals() else sem_acento(nome)  # nome sem instrução do folheto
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
        pedacos = CORRECOES_LEITURA[bruta].split() if "CORRECOES_LEITURA" in globals() and bruta in CORRECOES_LEITURA else separar_grudada(bruta)  # correção conhecida ou separação da grudada
        for pedaco in pedacos:  # passa pelos pedaços separados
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
    if "caroco" in a | b and ("sem" in a) != ("sem" in b):  # sem caroço de um lado só
        return True  # azeitona sem caroço nunca casa com com caroço
    if (a & SUBTIPOS_FORTES) != (b & SUBTIPOS_FORTES):  # subtipo forte de um lado só é outro produto
        return True  # barbecue, baby e niágara não casam com o comum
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
    marcas_comuns = comuns & MARCAS  # marca em comum dos dois nomes
    tipos_comuns = comuns & TIPOS_PALAVRA  # tipo em comum dos dois nomes
    if marcas_comuns and tipos_comuns and contencao >= 0.66 and jaccard >= 0.33:  # mesmo tipo e mesma marca, descrição a mais de um lado
        return True, contencao + jaccard  # casa sem misturar marca nem tipo
    if tipos_comuns and contencao >= 0.75 and jaccard >= 0.4 and not ((a & MARCAS) and (b & MARCAS)):  # mesmo tipo e um lado sem marca
        return True, contencao + jaccard  # casa e a ambiguidade de marca é barrada no agrupamento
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
    escolhido = min(nomes_com_dia, key=nota)[0]  # nome mais limpo do grupo
    return nome_exibicao(escolhido) or escolhido  # devolve o nome limpo para a tela
def separar_tipo_marca(nome):  # separa o nome em produto (tipo) e marca, para a tabela e para a tela
    nome = nome_exibicao(nome) or nome  # nome limpo antes de separar produto e marca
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
# Correções de leitura conhecidas, para o nome exibido não sair grudado nem errado.  # correções conhecidas do leitor
CORRECOES_LEITURA = {"iqfaurora": "iqf aurora", "esobrecoxa": "e sobrecoxa", "esobrecoxas": "e sobrecoxas", "filedecoxa": "file de coxa", "filedecoxas": "file de coxas", "iqfsadia": "iqf sadia", "iqfcopacol": "iqf copacol", "congeladaa": "congelada", "dorlana": "doriana", "orlana": "doriana", "mussarela": "muçarela", "mucarela": "muçarela", "paodequeijo": "pão de queijo", "paodeforma": "pão de forma", "paodealho": "pão de alho", "extratodetomate": "extrato de tomate", "leitedecoco": "leite de coco", "saboneteliquido": "sabonete líquido", "limpadormultiuso": "limpador multiuso", "aguamineralcom": "água mineral com", "azeitonasverdes": "azeitonas verdes", "semcarocos": "sem caroço", "bebidaisotonica": "bebida isotônica", "cafecappuccino": "café cappuccino", "cafeemcapsulas": "café em cápsulas", "cafesoluvel": "café solúvel", "carnebovina": "carne bovina", "jerkedbeeffriboi": "jerked beef friboi", "empanadodefrango": "empanado de frango", "auroratipos": "aurora tipos", "refrigerantefanta": "refrigerante fanta", "espumantedolce": "espumante dolce", "iogurtecompolpa": "iogurte com polpa", "queijomussarela": "queijo muçarela", "requeijaocremoso": "requeijão cremoso", "fraldadescartavel": "fralda descartável", "antissepticobucal": "antisséptico bucal", "variostipos": "vários tipos", "variossabores": "vários sabores", "pacotecom": "pacote com", "frascocom": "frasco com", "pouchcom": "pouch com", "tpcom": "tp com", "caixacom": "caixa com", "bandejacom": "bandeja com", "comsal": "com sal", "semsal": "sem sal", "folhadupla": "folha dupla", "hastesflexiveis": "hastes flexíveis", "molhodetomate": "molho de tomate", "docedeleite": "doce de leite", "farinhadetrigo": "farinha de trigo", "milhoparapipoca": "milho para pipoca", "oleomistodesoja": "óleo misto de soja", "chocolateempo": "chocolate em pó", "achocolatadoem": "achocolatado em", "suinafrimesa": "suína frimesa", "congeladafriboi": "congelada friboi", "moidafriboi": "moída friboi", "frangoseara": "frango seara", "zipsadia": "zip sadia", "filedetilapia": "filé de tilápia", "coxadefrango": "coxa de frango", "sucode": "suco de", "uvatinto": "uva tinto", "arrozprato": "arroz prato", "feijaocarioca": "feijão carioca", "batatadoce": "batata-doce", "batata": "batata", "cerejaimportada": "cereja importada", "congeladacancao": "congelada canção", "congeladolar": "congelado lar", "defrango": "de frango", "evisceradacosta": "eviscerada costa", "frangoa": "frango a", "passarinho": "passarinho", "taoataca": "jerked beef", "fribei": "friboi", "hrooty": "frooty", "i0gurte": "iogurte", "peixesalgado": "peixe salgado", "queijotipo": "queijo tipo", "cremedental": "creme dental", "moleculartresemme": "molecular tresemmé", "shoulderstipos": "shoulders tipos", "johnsonsbaby": "johnson's baby"}  # mapa de correções de leitura
# Acentos e caixa certa das palavras mais vistas na tela.  # acentos das palavras da tela
ACENTOS = {"acem": "acém", "file": "filé", "linguica": "linguiça", "suina": "suína", "suino": "suíno", "moida": "moída", "moido": "moído", "brocolis": "brócolis", "acai": "açaí", "pao": "pão", "feijao": "feijão", "acucar": "açúcar", "cafe": "café", "oleo": "óleo", "agua": "água", "sanitaria": "sanitária", "requeijao": "requeijão", "mucarela": "muçarela", "parmesao": "parmesão", "tres": "três", "pocos": "poços", "antisseptico": "antisséptico", "isotonica": "isotônica", "capsula": "cápsula", "capsulas": "cápsulas", "soluvel": "solúvel", "liquido": "líquido", "liquida": "líquida", "higienico": "higiênico", "descartavel": "descartável", "flexiveis": "flexíveis", "flexivel": "flexível", "caroco": "caroço", "carocos": "caroço", "maca": "maçã", "melao": "melão", "mamao": "mamão", "limao": "limão", "maracuja": "maracujá", "contrafile": "contrafilé", "coxao": "coxão", "musculo": "músculo", "camarao": "camarão", "abobora": "abóbora", "berinjela": "berinjela", "pimentao": "pimentão", "peru": "peru", "cancao": "canção", "jundia": "jundiaí", "itambe": "itambé", "piracanjuba": "piracanjuba", "tresemme": "tresemmé", "coracoes": "corações", "grao": "grão", "bico": "bico", "sache": "sachê", "pessego": "pêssego", "kiwi": "kiwi", "niagara": "niágara", "cabotia": "cabotiá", "japonesa": "japonesa", "italiana": "italiana", "frances": "francês", "inglesa": "inglesa", "lactea": "láctea", "culinario": "culinário", "energetico": "energético", "alcool": "álcool", "desinfetante": "desinfetante", "amaciante": "amaciante", "detergente": "detergente", "sabonete": "sabonete", "shampoo": "shampoo", "condicionador": "condicionador", "absorvente": "absorvente", "fralda": "fralda", "guardanapo": "guardanapo", "toalha": "toalha", "papel": "papel", "cerveja": "cerveja", "refrigerante": "refrigerante", "espumante": "espumante", "vinho": "vinho", "suco": "suco", "uva": "uva", "manga": "manga", "goiaba": "goiaba", "banana": "banana", "laranja": "laranja", "tomate": "tomate", "cebola": "cebola", "cenoura": "cenoura", "beterraba": "beterraba", "chuchu": "chuchu", "abobrinha": "abobrinha", "morango": "morango", "pera": "pera", "melancia": "melancia", "mandioca": "mandioca", "batata": "batata", "alface": "alface", "cereja": "cereja", "alho": "alho", "azeitona": "azeitona", "azeitonas": "azeitonas", "verdes": "verdes", "sem": "sem", "com": "com", "sal": "sal", "sabor": "sabor", "sabores": "sabores", "tipos": "tipos", "tipo": "tipo", "varios": "vários", "varias": "várias", "fragrancias": "fragrâncias", "congelado": "congelado", "congelada": "congelada", "resfriado": "resfriado", "resfriada": "resfriada", "temperado": "temperado", "temperada": "temperada", "fatiado": "fatiado", "fatiada": "fatiada", "inteiro": "inteiro", "inteira": "inteira", "picado": "picado", "picada": "picada", "ralado": "ralado", "ralada": "ralada", "desfiado": "desfiado", "desfiada": "desfiada", "cozido": "cozido", "cozida": "cozida", "salgado": "salgado", "salgada": "salgada", "branco": "branco", "branca": "branca", "vermelho": "vermelho", "vermelha": "vermelha", "preto": "preto", "preta": "preta", "carioca": "carioca", "integral": "integral", "desnatado": "desnatado", "semidesnatado": "semidesnatado", "tradicional": "tradicional", "cremoso": "cremoso", "cremosa": "cremosa", "natural": "natural", "premium": "premium", "especial": "especial", "selecionado": "selecionado", "selecionada": "selecionada", "qualidade": "qualidade", "pacote": "pacote", "pote": "pote", "frasco": "frasco", "bandeja": "bandeja", "caixa": "caixa", "lata": "lata", "bisnaga": "bisnaga", "vidro": "vidro", "garrafa": "garrafa", "pouch": "pouch", "zip": "zip", "iqf": "IQF", "pc": "pc", "kg": "kg", "un": "un"}  # mapa de acentos da tela
# Trechos de instrução do folheto que nunca são nome de produto.  # instruções fora do nome
INSTRUCOES_NOME = [r"\bpreco\s+por\s+(quilo|kilo|kg)(\s+na\s+peca)?\b", r"\bpreco\s*por\s*\w+\b", r"\bmaximo\s+de\s+[\d.,]+\s*(kg|un|unidades)?\s*(por|para)?\s*(cliente|app|cartao|compra)?\b", r"\bvalid[oa]\s+para\s+ate\s+\d+\s*(un|unidades|kg)?\b", r"\bno\s+app\s+e\s+cartao\b", r"\bmeu\s+(assai|atacadao)\b", r"\ba\s+partir\s+de\b", r"\bleve\s+\d+\s+e\s+pague\s+\d+\b", r"\bcaixa\s+com\s+unidade\b", r"\bcaixa\s+com\s+\d+\s+unidade\b"]  # padrões de instrução do folheto
def limpar_instrucoes(texto):  # tira instrução do folheto e lixo grudado do texto do nome
    limpo = sem_acento(texto)  # texto sem acento para limpar
    for padrao in INSTRUCOES_NOME:  # passa pelos padrões de instrução
        limpo = re.sub(padrao, " ", limpo)  # tira a instrução achada
    limpo = re.sub(r"\b(miximo|mximo|mxmo|miximode|mimode|maimo)\w*\b", " ", limpo)  # tira máximo lido errado grudado
    limpo = re.sub(r"\b(preco|prepo|precopor|preopr|precoporqu|prepopor)\w*\b", " ", limpo)  # tira preço por quilo lido grudado
    limpo = re.sub(r"\b(cliente|clenteo|clinteo|app|cartao|cartio|appeartio|eapp|ecartio)\b", " ", limpo)  # tira cliente, app e cartão da instrução
    limpo = re.sub(r"\b(validopana|validopara|vinlidopara|ate4aon|ate4oun)\w*\b", " ", limpo)  # tira validade lida grudada
    limpo = re.sub(r"\b(cadxa|cadxacomisunade|caixacomisunade|caracomsundade|comisunade|comsundade)\w*\b", " ", limpo)  # tira caixa com unidade lido grudado
    limpo = re.sub(r"\s+", " ", limpo).strip()  # junta espaços repetidos
    return limpo  # devolve o nome sem instrução
def palavras_exibicao(nome):  # palavras limpas do nome para mostrar, com medida no fim
    texto = limpar_instrucoes(nome)  # nome sem instrução do folheto
    texto = texto.replace("coxas/sobrecoxas", "coxas e sobrecoxas").replace("coxa/sobrecoxa", "coxa e sobrecoxa").replace("ikg", "1kg")  # barra de coxas vira e.replace("comskg", "com 5kg").replace("0u", "ou")  # corrige trocas conhecidas do leitor
    texto, medidas = extrair_medidas(texto)  # separa as medidas do nome
    texto = re.sub(r"[^a-z0-9/]+", " ", texto)  # pontuação vira espaço, barra fica
    palavras = []  # palavras limpas na ordem do nome
    for bruta in texto.split():  # passa por cada palavra bruta
        if bruta in CORRECOES_LEITURA:  # palavra grudada conhecida
            pedacos = CORRECOES_LEITURA[bruta].split()  # pedaços corrigidos da palavra
        else:  # palavra comum do nome
            pedacos = separar_grudada(bruta)  # separa grudada conhecida
        for pedaco in pedacos:  # passa pelos pedaços separados
            pedaco = sem_acento(pedaco)  # pedaço sem acento para comparar
            if pedaco in ("app", "cliente", "cartao", "maximo", "minimo", "oferta", "promocao", "estoque", "limite", "desconto"):  # instrução não é nome
                continue  # pula a instrução
            if re.fullmatch(r"[a-z]*\d+[a-z]*", pedaco) and not re.fullmatch(r"\d+(g|kg|ml|l|un|cm)", pedaco):  # código estranho não é nome
                continue  # pula o código estranho
            if pedaco and pedaco not in palavras:  # palavra repetida entra uma vez
                palavras.append(pedaco)  # guarda a palavra limpa
    return palavras, medidas  # devolve palavras e medidas limpas
def nome_exibicao(nome):  # nome limpo para a tela, com acento, marca separada e medida no fim
    palavras, medidas = palavras_exibicao(nome)  # palavras e medidas limpas do nome
    if not palavras:  # nome só tinha instrução ou lixo
        return ""  # devolve vazio para a tela não mostrar lixo
    texto = " ".join(ACENTOS.get(palavra, palavra) for palavra in palavras)  # palavras com acento certo
    texto = texto[:1].upper() + texto[1:]  # primeira letra maiúscula
    for marca in ("Aurora", "Sadia", "Seara", "Perdigão", "Friboi", "Copacol", "Pamplona", "Rezende", "Bulnez", "Grano", "Listerine", "Bauducco", "Panco", "Nestlé", "Itambé", "Frimesa", "Batavo", "Vigor", "Piracanjuba", "Tirolez", "Jundiaí", "Frooty", "Canção", "Doriana", "Qualy", "Coamo", "Claybom", "Elefante", "Veja", "Minalba", "Always", "Pampers", "Johnson's", "Tresemmé", "Pantene", "Colgate", "Camil", "Kicaldo", "Albaruska", "Rkótima", "Condessa", "Bovmeat", "Reserva", "Bordon", "Zarbo", "Lar", "Itabom"):  # marcas com caixa certa
        texto = re.sub(r"\b" + re.escape(sem_acento(marca)) + r"\b", marca, texto, flags=re.I)  # marca com a caixa certa
    if medidas:  # nome tinha medida
        rotulos = []  # medidas escritas para a tela
        for medida in sorted(medidas):  # passa pelas medidas padronizadas
            if "x" in medida:  # medida múltipla, como caixa com vários pacotes
                rotulos.append(medida)  # medida múltipla como está padronizada
            elif medida.endswith("g") and int(medida[:-1]) >= 1000 and int(medida[:-1]) % 1000 == 0:  # quilos inteiros
                rotulos.append(f"{int(medida[:-1]) // 1000}kg")  # medida em quilos
            elif medida.endswith("ml") and int(medida[:-2]) >= 1000 and int(medida[:-2]) % 1000 == 0:  # litros inteiros
                rotulos.append(f"{int(medida[:-2]) // 1000}L")  # medida em litros
            else:  # medida comum em gramas, mililitros ou unidades
                rotulos.append(medida)  # medida como está padronizada
        texto += " " + " ".join(rotulos)  # medida vai no fim do nome
    return re.sub(r"\s+", " ", texto).strip()  # nome limpo pronto para a tela
def nome_valido(nome):  # diz se o nome é produto de verdade, e não fragmento ou instrução
    palavras, medidas = palavras_exibicao(nome)  # palavras limpas do nome
    if not palavras:  # nome só tinha instrução ou lixo
        return False  # fragmento vazio não entra na tela
    if palavras[0] in ("app", "sul", "branca", "grande", "cinta", "bandeja", "caixa", "origina", "november", "aaco24uneages", "aproveite", "participe", "meu", "elefante", "descafeinado", "ccassic", "iulieta", "odungapouxe", "costasul", "coringa"):  # começo de fragmento conhecido
        return False  # fragmento de bloco vizinho não entra
    if len(palavras) == 1:  # uma palavra só precisa ser tipo conhecido
        return palavras[0] in TIPOS_PALAVRA or singular(palavras[0]) in TIPOS_PALAVRA or bool(medidas)  # tipo conhecido ou marca com medida vale
    identidade_palavras, _medidas = identidade(nome)  # palavras de identidade do nome
    conhecidos = {palavra for palavra in identidade_palavras if palavra in VOCABULARIO or singular(palavra) in VOCABULARIO or palavra in MARCAS or palavra in TIPOS_PALAVRA or singular(palavra) in TIPOS_PALAVRA}  # palavras conhecidas do nome
    estranhas = [palavra for palavra in palavras if len(palavra) >= 9 and palavra not in VOCABULARIO and singular(palavra) not in VOCABULARIO and palavra not in MARCAS]  # palavras longas estranhas do nome
    if not conhecidos and len(estranhas) >= 2:  # só palavra estranha é lixo de leitura
        return False  # leitura sem produto não entra na tela
    if len(estranhas) >= 3 and len(conhecidos) <= 1:  # lixo domina o nome
        return False  # leitura misturada não entra na tela
    return True  # nome é produto exibível
def classificar_exibicao(nome, area=None, categoria=None):  # área e categoria certas para a tela, pelo nome limpo
    texto = sem_acento(nome_exibicao(nome) or nome)  # nome limpo sem acento para classificar
    if "linguica" in texto:  # linguiça só entra se for Aurora
        return ("misturas", "Linguiça Aurora") if "aurora" in texto else (None, None)  # outra marca fica fora
    if any(termo in texto for termo in ("bacon", "costela suina", "bisteca suina", "lombo suino", "pernil", "costelinha suina", "panceta", "paio")):  # porco não é boi
        return "misturas", "Suíno"  # categoria certa do porco
    if any(termo in texto for texto_termo in [texto] for termo in ("acem", "paleta sem osso", "coxao", "contrafile", "picanha", "fraldinha", "costela quadrada", "patinho", "lagarto", "maminha", "alcatra", "carne moida", "jerked", "hamburguer bovino", "cupim", "musculo", "aranha")):  # cortes de boi
        return "misturas", "Boi"  # categoria certa do boi
    if any(termo in texto for termo in ("frango", "coxa", "sobrecoxa", "sassami", "peito de frango", "file de peito", "coxinha da asa", "meio da asa", "empanado de frango", "steak de frango")):  # cortes de frango
        return "misturas", "Frango"  # categoria certa do frango
    if categoria and categoria not in ("Boi", "Frango", "Catálogo online"):  # categoria guardada aproveitável
        return area or "mercado", categoria  # mantém área e categoria guardadas
    return area or "mercado", categoria or "Mercearia"  # resto fica no mercado
def separar_produto_marca_limpo(nome):  # produto e marca separados do nome limpo, marca em qualquer posição
    exibicao = nome_exibicao(nome) or nome  # nome limpo para separar
    palavras, medidas = palavras_exibicao(nome)  # palavras limpas sem medida
    marcas = [palavra for palavra in palavras if palavra in MARCAS or singular(palavra) in MARCAS]  # marcas conhecidas no nome
    if marcas:  # nome tem marca conhecida
        marca = " ".join(ACENTOS.get(palavra, palavra) for palavra in marcas)  # marca com acento
        marca = marca[:1].upper() + marca[1:]  # marca com primeira letra maiúscula
        produto_palavras = [palavra for palavra in palavras if palavra not in marcas and palavra not in ("congelado", "congelada", "resfriado", "resfriada", "iqf", "tipos", "sabores", "fragrancias", "tradicional", "premium")]  # produto sem marca nem conservação
        produto = " ".join(ACENTOS.get(palavra, palavra) for palavra in produto_palavras)  # produto com acento
        return (produto[:1].upper() + produto[1:] if produto else exibicao), marca  # produto e marca separados
    return separar_tipo_marca(exibicao)  # sem marca conhecida, usa frase de tipo
def tamanho_exibicao(nome):  # tamanho, peso ou volume separado do nome, vazio quando não lido
    _palavras, medidas = palavras_exibicao(nome)  # medidas lidas do nome limpo
    rotulos = []  # medidas prontas para mostrar
    for medida in medidas:  # passa pelas medidas lidas
        if "x" in medida:  # medida múltipla de caixa ou pacote
            rotulos.append(medida)  # medida múltipla como padronizada
        elif medida.endswith("g") and int(medida[:-1]) >= 1000 and int(medida[:-1]) % 1000 == 0:  # quilos inteiros
            rotulos.append(f"{int(medida[:-1]) // 1000}kg")  # peso em quilos
        elif medida.endswith("ml") and int(medida[:-2]) >= 1000 and int(medida[:-2]) % 1000 == 0:  # litros inteiros
            rotulos.append(f"{int(medida[:-2]) // 1000}L")  # volume em litros
        else:  # gramas, mililitros ou unidades
            rotulos.append(medida)  # medida como padronizada
    return " ".join(rotulos)  # tamanho separado para tabela e casamento
