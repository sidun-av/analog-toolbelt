;; analog-toolbelt: point at things in the open schematic and layout windows.
;;
;;   load("/path/to/atb_show.il")
;;
;;   atbShow("M5" ?note "leaves saturation at ss, -40 C")        an instance
;;   atbShow("net:VOUT1" ?note "210 Ohm, one via")               a net
;;   atbShow(list(1.2:3.4 5.6:7.8) ?view "layout")               an area; a list of areas works too
;;   atbShow(list("M1" "M2" "net:TAIL") ?note "...")             several things as one mark
;;   atbShowRuler("net:A" "net:B")                               the narrowest gap between two things in a layout
;;   atbShowRuler(1.2:3.4 5.6:3.4)                               from point to point
;;   atbShowDim()      dim all but the marks      atbShowDim(?gray t)   and take its colour away
;;   atbShowLayers(list("M1" "M2"))               only these layers of a layout
;;   atbShowNormal()   the window as it was before atbShowDim and atbShowLayers
;;   atbShowFit()      zoom to all marks          atbShowRedraw()  draw them again
;;   atbShowList()     what is marked             atbShowClear()   take everything away, and atbShowNormal()
;;   atbShowPicture("/path/new.png")              what the window shows now
;;   atbShowTest()     try everything on the open window and report what works here
;;
;; Marks are highlight sets: an overlay on the window. The cellview is not changed, and read-only is fine.
;; Colours are the numbers 1 to 9, the layers y1 to y9 (drawing); atbShowTest() draws them all.
;; Notes are plain ASCII: the label font has no other letters.
;; A ruler is such a mark too, not one of Virtuoso's own: those belong to the cellview.

unless(boundp('atbMarks) atbMarks = makeTable("atbMarks" nil))
unless(boundp('atbShapeLimit) atbShapeLimit = 2000)      ; a bigger net is shown by its outline only
unless(boundp('atbBefore) atbBefore = nil)               ; how windows were before we dimmed them: (window name value)
unless(boundp('atbHidden) atbHidden = nil)               ; the layers that we have hidden: (technology layers)

procedure(atbIsPoint(x)
  listp(x) && length(x) == 2 && numberp(car(x)) && numberp(cadr(x))
)

procedure(atbIsBox(x)
  listp(x) && length(x) == 2 && atbIsPoint(car(x)) && atbIsPoint(cadr(x))
)

procedure(atbUnion(boxes)
  let((x0 y0 x1 y1)
    foreach(b boxes
      let(((ax min(xCoord(car(b)) xCoord(cadr(b)))) (bx max(xCoord(car(b)) xCoord(cadr(b))))
           (ay min(yCoord(car(b)) yCoord(cadr(b)))) (by max(yCoord(car(b)) yCoord(cadr(b)))))
        x0 = if(x0 min(x0 ax) ax)
        y0 = if(y0 min(y0 ay) ay)
        x1 = if(x1 max(x1 bx) bx)
        y1 = if(y1 max(y1 by) by)
      )
    )
    list(list(x0 y0) list(x1 y1))
  )
)

procedure(atbPlace(cv)
  strcat(cv~>libName "/" cv~>cellName "/" cv~>viewName)
)

;; Schematics and layouts; another view, such as a symbol, only when it is asked for by name. A cell is "ota" or
;; "lib/ota".
procedure(atbFits(cv view cell)
  cv && if(view cv~>viewName == view member(cv~>cellViewType list("schematic" "maskLayout"))) &&
    (!cell || cv~>cellName == cell || strcat(cv~>libName "/" cv~>cellName) == cell)
)

;; The cellview to look things up in and to mark. While a cell is edited in place there are two in the window: the
;; edited one comes first, the one around it when it is asked for by name.
procedure(atbCv(win view cell)
  let((shown edited)
    shown = win~>displayCellView                 ; while a cell is edited in place, win~>cellView is that cell
    edited = when(shown car(errset(geGetEditCellView(win) nil)))
    cond(
      (atbFits(edited view cell) edited)
      (atbFits(shown view cell) shown)
      (t nil)
    )
  )
)

;; The window to draw in: the current one if it fits, else the only one that does. Never a guess.
procedure(atbWindow(view cell)
  let((fit places now)
    fit = setof(w hiGetWindowList() atbCv(w view cell))
    now = hiGetCurrentWindow()
    foreach(w fit
      unless(member(atbPlace(atbCv(w view cell)) places) places = cons(atbPlace(atbCv(w view cell)) places))
    )
    cond(
      (!fit
        error("atb: no open window shows %s; open it first"
          if(view || cell strcat(if(cell cell "a cell") if(view strcat(" as " view) "")) "a schematic or a layout")))
      (member(now fit) now)
      (length(places) == 1 car(fit))
      (t error("atb: several windows are open (%s); say which with ?view and ?cell \"lib/cell\""
        buildString(places ", ")))
    )
  )
)

;; The device a name stands for. M5 and M5<2> are both found in the array M5<0:3>. Layout XL writes the path with
;; bars and numbers the devices of M5 "|M5.1", "|M5.2" or "|M5<0>", "|M5<1>": they are all M5.
procedure(atbInstances(cv name)
  let((exact names)
    names = list(name)
    when(cv~>cellViewType == "maskLayout"
      names = list(name strcat("|" name) strcat("|" buildString(parseString(name "/.") "|")))
    )
    foreach(n names
      unless(exact exact = dbFindAnyInstByName(cv n) || car(car(errset(dbFindMemInstByName(cv n) nil))))
    )
    if(exact list(exact)
      setof(i cv~>instances
        exists(n names exists(c list("." "<") strncmp(i~>name strcat(n c) strlen(n) + 1) == 0))))
  )
)

procedure(atbNoInstance(cv name)
  let((parts top)
    parts = parseString(name "/.")
    top = when(length(parts) > 1 car(atbInstances(cv car(parts))))
    if(top
      error("atb: %s is inside %s; open %s/%s, then point at %s" name car(parts) top~>libName top~>cellName
        buildString(cdr(parts) "/"))
      error("atb: no instance %s in %s" name atbPlace(cv)))
  )
)

procedure(atbNetFigs(net)
  append(setof(f net~>figs f) setof(f mapcar(lambda((p) p~>fig) net~>term~>pins) f))
)

procedure(atbNetShapes(cv name)
  let((shapes (net dbFindNetByName(cv name))
       (hint if(cv~>cellViewType == "maskLayout" "; if this layout has no connectivity use 'atb where'" "")))
    shapes = atbNetFigs(net)
    unless(shapes                                ; one bit of a bus is drawn as the bus
      foreach(m car(errset(dbGetSigNameMemNets(cv name) nil))
        shapes = append(atbNetFigs(dbFindNetByName(cv car(m))) shapes)
      )
    )
    cond(
      (shapes shapes)
      (net error("atb: net %s has no wires or shapes of its own in %s%s" name atbPlace(cv) hint))
      (t error("atb: no net %s in %s%s" name atbPlace(cv) hint))
    )
  )
)

;; ADE writes /M5 and /OUT.
procedure(atbBare(name)
  if(strncmp(name "/" 1) == 0 && strlen(name) > 1 substring(name 2 strlen(name) - 1) name)
)

;; Several names as one target.
procedure(atbResolveAll(cv targets)
  let((shapes boxes one (remark ""))
    foreach(target targets
      one = atbResolve(cv target)
      shapes = append(car(one) shapes)
      boxes = cons(cadr(one) boxes)
      remark = strcat(remark caddr(one))
    )
    list(shapes atbUnion(boxes) remark)
  )
)

;; Does the outline of a shape cover more than the shape? A rectangle and a straight wire fill theirs.
procedure(atbIsBent(f)
  let(((box f~>bBox) (width f~>width))
    cond(
      (f~>objType == "rect" nil)
      (numberp(width) && member(f~>objType list("path" "pathSeg"))
        abs(xCoord(cadr(box)) - xCoord(car(box)) - width) > 0.0001 &&
          abs(yCoord(cadr(box)) - yCoord(car(box)) - width) > 0.0001)
      (t t)
    )
  )
)

;; What to measure to: list(box layer bent). The shapes of a net have a layer; a device or an area has none. A via of
;; a net is left out: the metal above and below it is there as well.
procedure(atbSides(cv target)
  let((sides)
    cond(
      (stringp(target) && strncmp(target "net:" 4) == 0
        mapcar(lambda((f) list(f~>bBox f~>layerName atbIsBent(f)))
          setof(f atbNetShapes(cv atbBare(substring(target 5 strlen(target) - 4))) f~>layerName)))
      (listp(target) && target && !exists(x target !stringp(x))
        foreach(x target sides = append(atbSides(cv x) sides))
        sides)
      (t mapcar(lambda((b) list(b nil nil)) car(atbResolve(cv target))))
    )
  )
)

;; The two ends of the gap between two boxes in one direction, or the middle of what they share.
procedure(atbGap(a0 a1 b0 b1)
  cond(
    (a1 < b0 list(a1 b0))
    (b1 < a0 list(a0 b1))
    (t list((max(a0 b0) + min(a1 b1)) / 2.0 (max(a0 b0) + min(a1 b1)) / 2.0))
  )
)

;; The narrowest place between two things: list(point point layer bent). Two nets are compared layer by layer. An
;; outline is never smaller than its shape, so when the winners are not bent no other pair can be closer.
procedure(atbNearest(cv from to)
  let((x y d best where (as atbSides(cv from)) (bs atbSides(cv to)))
    unless(as && bs error("atb: nothing to measure to: a net has no shapes on a layer"))
    when(length(as) * length(bs) > 20000
      error("atb: %d by %d shapes are too many to compare; give one side as an area or a point" length(as) length(bs)))
    foreach(a as
      foreach(b bs
        when(!cadr(a) || !cadr(b) || cadr(a) == cadr(b)
          x = atbGap(xCoord(car(car(a))) xCoord(cadr(car(a))) xCoord(car(car(b))) xCoord(cadr(car(b))))
          y = atbGap(yCoord(car(car(a))) yCoord(cadr(car(a))) yCoord(car(car(b))) yCoord(cadr(car(b))))
          d = (cadr(x) - car(x)) * (cadr(x) - car(x)) + (cadr(y) - car(y)) * (cadr(y) - car(y))
          when(!best || d < best
            best = d
            where = list(list(car(x) car(y)) list(cadr(x) cadr(y)) cadr(a) || cadr(b) caddr(a) || caddr(b))
          )
        )
      )
    )
    unless(where error("atb: the two nets have no layer in common"))
    where
  )
)

procedure(atbLength(from to)
  let((dx dy)
    dx = xCoord(to) - xCoord(from)
    dy = yCoord(to) - yCoord(from)
    sqrt(1.0 * dx * dx + 1.0 * dy * dy)
  )
)

;; A ruler from point to point, or across the narrowest gap when an end is a thing. The number is in front of the
;; note, and it is measured again each time the ruler is drawn.
procedure(atbResolveRuler(cv from to)
  let((ends size dx dy)
    unless(cv~>cellViewType == "maskLayout" error("atb: a ruler needs a layout, %s is none" atbPlace(cv)))
    ends = if(atbIsPoint(from) && atbIsPoint(to)
      list(from to nil nil)
      atbNearest(cv if(atbIsPoint(from) list(from from) from) if(atbIsPoint(to) list(to to) to)))
    size = atbLength(car(ends) cadr(ends))
    unless(size > 0.0 || !nth(3 ends)
      error("atb: a bent shape is in the way, and only outlines are compared; give two points"))
    unless(size > 0.0 error("atb: nothing to measure: the two ends touch or overlap"))
    dx = abs(xCoord(cadr(ends)) - xCoord(car(ends))) * 1.0
    dy = abs(yCoord(cadr(ends)) - yCoord(car(ends))) * 1.0
    list(list(list('ruler car(ends) cadr(ends))) atbUnion(list(list(car(ends) cadr(ends))))
      strcat(sprintf(nil "; %.3f um" size)
        if(caddr(ends) sprintf(nil " on %s" caddr(ends)) "")
        if(dx > 0.0 && dy > 0.0 sprintf(nil ", dx %.3f, dy %.3f" dx dy) "")
        if(nth(3 ends) ", at least: a bent shape is measured by its outline" ""))
      sprintf(nil if(nth(3 ends) ">= %.3f um" "%.3f um") size))
  )
)

;; What to draw for a target: list(shapes box remark), and for a ruler its number. A shape is a box, a database
;; figure or list('ruler point point).
procedure(atbResolve(cv target)
  let((shapes box found name)
    cond(
      (atbIsBox(target) list(list(target) atbUnion(list(target)) ""))
      (listp(target) && target && !exists(b target !atbIsBox(b)) list(target atbUnion(target) ""))
      (listp(target) && target && !exists(b target !stringp(b)) atbResolveAll(cv target))
      (listp(target) && length(target) == 3 && car(target) == 'ruler atbResolveRuler(cv cadr(target) caddr(target)))
      (stringp(target) && strncmp(target "net:" 4) == 0 && strlen(target) > 4
        shapes = atbNetShapes(cv atbBare(substring(target 5 strlen(target) - 4)))
        box = atbUnion(mapcar(lambda((f) f~>bBox) shapes))
        if(length(shapes) > atbShapeLimit
          list(list(box) box sprintf(nil "; %d shapes, so only the outline" length(shapes)))
          list(shapes box "")))
      (stringp(target) && target != "" && target != "net:"
        name = atbBare(target)
        found = atbInstances(cv name)
        unless(found atbNoInstance(cv name))
        shapes = mapcar(lambda((i) i~>bBox) found)
        list(shapes atbUnion(shapes)
          cond(
            (length(found) > 1 sprintf(nil "; %d devices" length(found)))
            (rexMatchp(":" car(found)~>name) && car(found)~>name != name       ; M5<2> of the array M5<0:3>
              sprintf(nil "; it is drawn as %s" car(found)~>name))
            (t ""))))
      (t error("atb: point at \"M5\", \"net:OUT\", list(x0:y0 x1:y1), or a list of names or of such boxes"))
    )
  )
)

;; The line, a bar at each end and at most 20 ticks at round distances, every fifth one longer.
procedure(atbDrawRuler(set from to tick)
  let((size ux uy step at n long done)
    size = atbLength(from to)
    ux = (xCoord(to) - xCoord(from)) / size
    uy = (yCoord(to) - yCoord(from)) / size
    foreach(s '(500.0 200.0 100.0 50.0 20.0 10.0 5.0 2.0 1.0 0.5 0.2 0.1 0.05 0.02 0.01 0.005 0.002 0.001)
      when(size / s <= 20.0 step = s)
    )
    done = geAddHilightLine(set list(from to))
    foreach(p list(from to)
      geAddHilightLine(set list(list(xCoord(p) - uy * tick yCoord(p) + ux * tick)
        list(xCoord(p) + uy * tick yCoord(p) - ux * tick)))
    )
    when(step
      n = 1
      at = step
      while(at < size - 0.01 * step
        long = if(n == 5 0.8 0.4) * tick
        geAddHilightLine(set list(list(xCoord(from) + ux * at yCoord(from) + uy * at)
          list(xCoord(from) + ux * at - uy * long yCoord(from) + uy * at + ux * long)))
        at = at + step
        n = if(n == 5 1 n + 1)
      )
    )
    done
  )
)

procedure(atbDrawShape(set shape tick)
  cond(
    (listp(shape) && car(shape) == 'ruler atbDrawRuler(set cadr(shape) caddr(shape) tick))
    (atbIsBox(shape) geAddHilightRectangle(set shape))
    (shape~>objType == "line" geAddHilightLine(set shape~>points))
    (t car(errset(geAddHilightFig(set shape) nil)) || geAddHilightRectangle(set shape~>bBox))
  )
)

;; Break a note into short lines at spaces.
procedure(atbLines(note width)
  let((lines (line ""))
    foreach(word parseString(note " \n")
      cond(
        (line == "" line = word)
        (strlen(line) + strlen(word) < width line = strcat(line " " word))
        (t lines = cons(line lines) line = word)
      )
    )
    if(line == "" reverse(lines) reverse(cons(line lines)))
  )
)

procedure(atbDrawText(set x y text height)
  geAddHilightLabel(set list(x y) text "lowerLeft" "R0" "stick" height t)
)

procedure(atbViewHeight(win)
  let(((view car(errset(hiGetViewBBox(win) nil)) || win~>displayCellView~>bBox))
    abs(yCoord(cadr(view)) - yCoord(car(view)))
  )
)

;; Where the lowest line of a note goes: above the marked place, below it, or as many lines further as it takes to
;; keep clear of the notes of other marks. The room it takes is kept in the mark; the width of a letter is a guess.
procedure(atbNoteAt(cv mark lines height)
  let((x wide tall up down places rooms y)
    wide = 0.8 * height * apply('max cons(1 mapcar('strlen lines)))
    tall = 1.5 * height * length(lines)
    x = xCoord(car(mark->box))
    up = yCoord(cadr(mark->box)) + 0.6 * height
    down = yCoord(car(mark->box)) - 0.1 * height - tall
    rooms = setof(r mapcar(lambda((m) if(equal(m->target mark->target) nil m->room)) arrayref(atbMarks atbPlace(cv))) r)
    foreach(n '(5 4 3 2 1 0)
      places = cons(up + 1.5 * n * height cons(down - 1.5 * n * height places))
    )
    y = car(exists(p places
      !exists(r rooms
        x < xCoord(cadr(r)) && xCoord(car(r)) < x + wide && p < yCoord(cadr(r)) && yCoord(car(r)) < p + tall)))
    unless(y y = up)
    mark->room = list(list(x y) list(x + wide y + tall))
    y
  )
)

;; The size of a note follows the view. If it cannot be drawn, the frame stays.
procedure(atbDraw(win cv mark)
  let((set height x y drawn sure lines (found atbResolve(cv mark->target)))
    set = geCreateHilightSet(cv list(sprintf(nil "y%d" mark->color) "drawing"))
    unless(set error("atb: this process has no colour %d; try another ?color" mark->color))
    mark->set = set
    mark->mute = nil
    height = atbViewHeight(win) / 40.0
    foreach(s car(found)
      drawn = errset(atbDrawShape(set s 0.4 * height) nil) || drawn
      when(car(drawn) sure = t)
    )
    mark->sure = sure                            ; the reference promises an object for each shape, nil means failure
    unless(drawn
      atbErase(mark)
      error("atb: Virtuoso would not draw the mark; atbShowTest() tells why")
    )
    lines = reverse(atbLines(if(nth(3 found) strcat(nth(3 found) " " mark->note) mark->note) 28))
    x = xCoord(car(mark->box))
    when(lines y = atbNoteAt(cv mark lines height))
    foreach(line lines
      unless(car(errset(atbDrawText(set x y line height) nil)) mark->mute = t)
      y = y + 1.5 * height
    )
    set->enable = t
    set
  )
)

procedure(atbErase(mark)
  mark->room = nil
  when(mark->set
    errset(geDeleteHilightSet(mark->set) nil)
    mark->set = nil
  )
)

;; The window counts in the coordinates of the cell it shows, also while a cell inside it is edited in place.
procedure(atbZoomTo(win cv box)
  when(cv != win~>displayCellView
    box = atbUnion(list(mapcar(lambda((p) geEditToWindowPoint(win p)) box)))
  )
  hiZoomIn(win box)
)

;; Three times the size of the target, but never so close that the surroundings are lost.
procedure(atbZoom(win cv box)
  let((w h cx cy (least if(cv~>cellViewType == "maskLayout" 2.0 3.0)))
    w = xCoord(cadr(box)) - xCoord(car(box))
    h = yCoord(cadr(box)) - yCoord(car(box))
    cx = (xCoord(car(box)) + xCoord(cadr(box))) / 2.0
    cy = (yCoord(car(box)) + yCoord(cadr(box))) / 2.0
    errset(hiRaiseWindow(win) nil)               ; behind another window or tab a mark shows nothing
    h = 1.5 * max(h w / 1.5 least / 3.0)
    atbZoomTo(win cv list(list(cx - 1.5 * h cy - h) list(cx + 1.5 * h cy + h)))
  )
)

procedure(atbNextColor(marks)
  let((free)
    foreach(n '(9 8 7 6 5 4 3 2 1)
      unless(exists(m marks m->color == n) free = n)
    )
    if(free free 1)
  )
)

procedure(atbMark(win cv target note color zoom)
  let((found mark marks old)
    unless(stringp(note) error("atb: ?note is a text in quotes"))
    unless(!color || (fixp(color) && color >= 1 && color <= 9) error("atb: ?color is a number from 1 to 9"))
    found = atbResolve(cv target)
    old = arrayref(atbMarks atbPlace(cv))
    marks = setof(m old !equal(m->target target))
    mark = list(nil 'target target 'note note 'color if(color color atbNextColor(marks)) 'box cadr(found)
      'set nil 'mute nil 'sure nil 'room nil)
    when(zoom atbZoom(win cv cadr(found)))
    atbDraw(win cv mark)
    foreach(m old                                ; the old mark goes only after the new one is there
      when(equal(m->target target) atbErase(m))
    )
    setarray(atbMarks atbPlace(cv) append(marks list(mark)))
    hiRedraw(win)
    sprintf(nil "marked in %s, colour %d%s%s%s%s" atbPlace(cv) mark->color caddr(found)
      if(cv == win~>displayCellView "" strcat("; it is edited in place inside " win~>displayCellView~>cellName))
      if(mark->sure "" "; Virtuoso does not confirm the frame, ask whether it is there")
      if(mark->mute "; the note could not be drawn, say it in the chat" ""))
  )
)

procedure(atbShow(target @key (note "") (color nil) (zoom t) (view nil) (cell nil))
  let(((win atbWindow(view cell)))
    atbMark(win atbCv(win view cell) target note color zoom)
  )
)

;; An end is a point, or a thing as in atbShow: then the ruler lies across the narrowest gap.
procedure(atbShowRuler(from to @key (note "") (color nil) (zoom t) (view "layout") (cell nil))
  let(((win atbWindow(view cell)))
    atbMark(win atbCv(win view cell) list('ruler from to) note color zoom)
  )
)

;; ---- the look of the window. What was there before is kept, atbShowNormal() brings it back ----

procedure(atbText(name)
  if(stringp(name) name get_pname(name))
)

;; Set a property of a window and remember what it was, once.
procedure(atbSet(win name value)
  unless(exists(b atbBefore car(b) == win && cadr(b) == name)
    atbBefore = cons(list(win name get(win name)) atbBefore)
  )
  putprop(win value name)
)

;; The properties of a window that have to do with dimming. A window takes any property that it is given, also one
;; that means nothing to it, so that reading a value back proves little; being listed before we set it does.
procedure(atbDimNames(win)
  setof(n win~>? rexMatchp("[dD]im" atbText(n)))
)

;; Newer versions can dim to gray. The name of that property differs, so it is looked up.
procedure(atbGrayName(win)
  car(setof(n atbDimNames(win) rexMatchp("[gG]r[ae]y" atbText(n))))
)

procedure(atbShowDim(@key (percent nil) (gray nil) (view nil) (cell nil))
  let((name listed (win atbWindow(view cell)))
    listed = exists(n car(errset(atbDimNames(win) nil)) atbText(n) == "dimmingOn")
    unless(!percent || (fixp(percent) && percent >= 0 && percent <= 100)
      error("atb: ?percent is a number from 0 to 100"))
    when(gray
      name = atbGrayName(win)
      unless(name error("atb: this Virtuoso has no property for gray dimming; use atbShowDim() without ?gray"))
    )
    errset(atbSet(win 'dimmingScope "all") nil)  ; a schematic may know no scope
    when(percent atbSet(win 'dimmingIntensity percent))
    when(name atbSet(win name t))
    atbSet(win 'dimmingOn t)
    hiRedraw(win)
    sprintf(nil "dimmed%s, intensity %L%s; atbShowNormal() ends it" if(gray " to gray" "") win~>dimmingIntensity
      if(listed "" " (this window lists no such property: look whether anything changed)"))
  )
)

;; Our own colours are layers as well, y1 to y9: they stay.
procedure(atbShowLayers(names @key (view "layout") (cell nil))
  let((tech all win)
    win = atbWindow(view cell)
    tech = techGetTechFile(atbCv(win view cell))
    all = leGetValidLayerList(tech)
    unless(listp(names) && names && !exists(n names !stringp(n))
      error("atb: name the layers to keep: atbShowLayers(list(\"M1\" \"M2\"))"))
    foreach(n names
      unless(exists(l all car(l) == n) error("atb: this technology has no layer %s in use" n))
    )
    unless(exists(h atbHidden car(h) == tech)
      atbHidden = cons(list(tech setof(l all leIsLayerVisible(l tech))) atbHidden)
    )
    foreach(l all
      leSetLayerVisible(l if(member(car(l) names) || rexMatchp("^y[0-9]$" car(l)) t nil) tech)
    )
    hiRedraw(win)
    sprintf(nil "only %s; atbShowNormal() brings the rest back" buildString(names ", "))
  )
)

procedure(atbShowNormal()
  let(((n length(atbBefore) + length(atbHidden))
       (windows hiGetWindowList()))
    foreach(b atbBefore                          ; a window may have been closed since
      when(member(car(b) windows) errset(putprop(car(b) caddr(b) cadr(b)) nil))
    )
    foreach(h atbHidden
      foreach(l leGetValidLayerList(car(h))
        errset(leSetLayerVisible(l if(member(l cadr(h)) t nil) car(h)) nil)
      )
    )
    atbBefore = nil
    atbHidden = nil
    foreach(w windows
      when(w~>cellView hiRedraw(w))
    )
    if(n > 0 "the windows look as before" "nothing was dimmed or hidden")
  )
)

;; What the window shows now, so that whoever cannot see the screen can check the marks. Never over an existing file.
procedure(atbShowPicture(path @key (view nil) (cell nil))
  let(((win atbWindow(view cell)))
    unless(stringp(path) && strlen(path) > 5 && substring(path 1 1) == "/" &&
        substring(path strlen(path) - 3 4) == ".png"
      error("atb: give the whole path of a new file, /.../name.png"))
    when(isFile(path) error("atb: %s exists already; choose a new name" path))
    hiRedraw(win)
    hiWindowSaveImage(?target win ?path path ?format "png")
    unless(isFile(path) error("atb: Virtuoso did not write %s" path))
    sprintf(nil "saved %s" path)
  )
)

;; Draw all marks of a window again, where their targets are now. A device may have been moved, renamed or deleted.
procedure(atbDrawAll(win cv zoom)
  let((marks found kept (drawn 0))
    marks = arrayref(atbMarks atbPlace(cv))
    foreach(m marks
      found = car(errset(atbResolve(cv m->target) nil))
      atbErase(m)
      when(found
        m->box = cadr(found)
        kept = cons(m kept)
      )
    )
    when(zoom && kept atbZoom(win cv atbUnion(mapcar(lambda((m) m->box) kept))))
    foreach(m reverse(kept)
      when(errset(atbDraw(win cv m) nil) drawn = drawn + 1)
    )
    hiRedraw(win)
    strcat(sprintf(nil "%d marks in %s" drawn atbPlace(cv))
      if(length(marks) > drawn sprintf(nil "; %d no longer found" length(marks) - drawn) ""))
  )
)

procedure(atbShowRedraw(@key (view nil) (cell nil))
  let(((win atbWindow(view cell)))
    atbDrawAll(win atbCv(win view cell) nil)
  )
)

procedure(atbShowFit(@key (view nil) (cell nil))
  let((cv (win atbWindow(view cell)))
    cv = atbCv(win view cell)
    unless(arrayref(atbMarks atbPlace(cv)) error("atb: nothing is marked in %s" atbPlace(cv)))
    atbDrawAll(win cv t)
  )
)

procedure(atbPlaces()
  let((places)
    foreach(place atbMarks places = cons(place places))
    places
  )
)

procedure(atbShowList()
  let((all)
    foreach(place atbPlaces()
      foreach(m arrayref(atbMarks place)
        all = cons(sprintf(nil "%s: %s, colour %d, %s" place
          cond(
            (stringp(m->target) m->target)
            (atbIsBox(m->target) sprintf(nil "%L" m->target))
            (car(m->target) == 'ruler "ruler")
            (stringp(car(m->target)) buildString(m->target ", "))
            (t sprintf(nil "%d areas" length(m->target))))
          m->color m->note) all)
      )
    )
    reverse(all)
  )
)

procedure(atbShowClear()
  let(((n 0))
    foreach(place atbPlaces()                    ; a copy: the table changes on the way
      foreach(m arrayref(atbMarks place)
        atbErase(m)
        n = n + 1
      )
      setarray(atbMarks place nil)
    )
    atbShowNormal()                              ; draws the windows again as well
    sprintf(nil "%d marks removed" n)
  )
)

;; ---- self-test. The report names nothing of yours, so it can be sent to someone ----

;; The message of an error, for example ("car" 0 t nil ("*Error* car: argument #1 should be a list" 5)). Of what
;; stands behind the text only symbols and numbers are taken: a string there may be a name from the design.
procedure(atbReason(why)
  let(((message if(listp(why) nth(4 why) why)) text)
    text = if(listp(message) car(message) message)
    if(stringp(text)
      when(listp(message)
        foreach(x cdr(message)
          when(symbolp(x) || numberp(x) text = sprintf(nil "%s %L" text x))
        )
      )
      text = "no message")
    text
  )
)

procedure(atbTry(name action possible)
  let((result why)
    when(possible
      result = errset(funcall(action) nil)
      unless(result why = errset.errset)         ; read at once: the next errset forgets it
    )
    why = atbReason(why)
    sprintf(nil "%-26s %s\n" name
      cond(
        (!possible "nothing here to try it on")
        ((result && car(result)) "works")
        (result "DOES NOT WORK: returned nil")
        (rexMatchp("atb: " why) "DOES NOT WORK: refused by a check of its own")      ; that text has names in it
        (t strcat("DOES NOT WORK: " why)))
    )
  )
)

;; What the database looks like here, in numbers.
procedure(atbFacts(cv)
  let(((bars 0) (arrays 0) (seen 0) kinds)
    foreach(i cv~>instances
      when(strncmp(i~>name "|" 1) == 0 bars = bars + 1)
      when(rexMatchp("<" i~>name) arrays = arrays + 1)
    )
    foreach(n cv~>nets
      seen = seen + 1
      when(seen <= 200
        foreach(f atbNetFigs(n)
          unless(member(f~>objType kinds) kinds = cons(f~>objType kinds))
        )
      )
    )
    sprintf(nil "%-26s %d, with a bar %d, arrays %d\n%-26s %d, drawn as: %s\n" "instances" length(cv~>instances) bars
      arrays "nets" seen if(kinds buildString(kinds " ") "nothing"))
  )
)

;; A property is set, read again and put back.
procedure(atbTryDim(win)
  let((was seen)
    was = win~>dimmingOn
    win~>dimmingOn = t
    seen = win~>dimmingOn
    win~>dimmingOn = was
    seen && equal(win~>dimmingOn was)
  )
)

;; The first visible layer is hidden and shown again.
procedure(atbTryLayer(tech)
  let((l hidden)
    l = car(setof(x leGetValidLayerList(tech) leIsLayerVisible(x tech)))
    when(l
      leSetLayerVisible(l nil tech)
      hidden = !leIsLayerVisible(l tech)
      leSetLayerVisible(l t tech)
      hidden && leIsLayerVisible(l tech)
    )
  )
)

procedure(atbShowTest(@key (view nil) (cell nil))
  let((win cv place kept set sets box size dirty inst net layout names (report ""))
    win = atbWindow(view cell)
    cv = atbCv(win view cell)
    place = atbPlace(cv)
    kept = arrayref(atbMarks place)
    foreach(m append(kept arrayref(atbMarks "self-test")) atbErase(m))
    setarray(atbMarks "self-test" nil)
    setarray(atbMarks place nil)
    box = if(atbIsBox(cv~>bBox) cv~>bBox list(list(0 0) list(1 1)))
    size = max(yCoord(cadr(box)) - yCoord(car(box)) 1.0) / 20.0
    inst = car(cv~>instances)~>name
    net = car(exists(n cv~>nets atbNetFigs(n)))~>name
    dirty = cv~>modifiedButNotSaved
    layout = cv~>cellViewType == "maskLayout"
    names = mapcar('atbText car(errset(atbDimNames(win) nil)))         ; before anything is set
    report = sprintf(nil "atb show test, %s, %s\n" cv~>cellViewType getVersion())
    foreach(step list(
        list("negative coordinates" lambda(() length(list(-1.5:-2.5 -3.5:4.5)) == 2) t)
        list("geCreateHilightSet" lambda(() set = geCreateHilightSet(cv list("y1" "drawing"))) t)
        list("geAddHilightRectangle" lambda(() geAddHilightRectangle(set box)) t)
        list("geAddHilightLine" lambda(() geAddHilightLine(set list(car(box) cadr(box)))) t)
        list("geAddHilightFig" lambda(() geAddHilightFig(set car(cv~>shapes))) cv~>shapes)
        list("geAddHilightLabel" lambda(() atbDrawText(set xCoord(car(box)) yCoord(cadr(box)) "atb" size)) t)
        list("enable" lambda(() set->enable = t) t)
        list("geDeleteHilightSet" lambda(() geDeleteHilightSet(geCreateHilightSet(cv list("y2" "drawing")))) t)
        list("dbFindAnyInstByName" lambda(() dbFindAnyInstByName(cv inst)) inst)
        list("dbFindMemInstByName" lambda(() dbFindMemInstByName(cv inst) t) inst)
        list("dbFindNetByName" lambda(() dbFindNetByName(cv net)) net)
        list("hiGetViewBBox" lambda(() hiGetViewBBox(win)) t)
        list("hiRaiseWindow" lambda(() hiRaiseWindow(win) t) t)
        list("atbShow, a device" lambda(() atbMark(win cv inst "a note that is long enough for two lines" nil t)) inst)
        list("atbShow, a net" lambda(() atbMark(win cv strcat("net:" net) "a net" nil nil)) net)
        list("atbShow, an area" lambda(() atbMark(win cv list(car(box) cadr(box)) "an area" nil t)) t)
        list("atbShow, the same again" lambda(() atbMark(win cv list(car(box) cadr(box)) "again" nil nil)) t)
        list("atbShow, two at once" lambda(() atbMark(win cv list(inst strcat("net:" net)) "two" nil nil)) inst && net)
        list("atbShowRuler" lambda(() atbMark(win cv list('ruler car(box) cadr(box)) "" nil nil)) layout)
        list("dimming" lambda(() atbTryDim(win)) member("dimmingOn" names))
        list("gray dimming" lambda(() atbGrayName(win)) car(errset(atbGrayName(win) nil)))
        list("layers" lambda(() atbTryLayer(techGetTechFile(cv))) layout)
        list("hiWindowSaveImage" lambda(() isCallable('hiWindowSaveImage)) t)
        list("a wrong name is refused" lambda(() !errset(atbMark(win cv "no such device" "" nil nil) nil)) t)
        list("notes" lambda(() arrayref(atbMarks place) && !exists(m arrayref(atbMarks place) m->mute)) t)
        list("atbShowList" lambda(() atbShowList()) t)
        list("frames are confirmed"
          lambda(() arrayref(atbMarks place) && !exists(m arrayref(atbMarks place) !m->sure)) t)
        list("atbShowRedraw" lambda(() atbDrawAll(win cv nil) exists(m arrayref(atbMarks place) m->set)) t)
        list("atbShowFit" lambda(() atbDrawAll(win cv t) exists(m arrayref(atbMarks place) m->set)) t))
      report = strcat(report atbTry(car(step) cadr(step) caddr(step)))
    )
    foreach(m arrayref(atbMarks place) atbErase(m))
    setarray(atbMarks place kept)
    when(set sets = list(set))
    foreach(n '(1 2 3 4 5 6 7 8 9)
      report = strcat(report atbTry(sprintf(nil "colour %d" n)
        lambda(()
          set = geCreateHilightSet(cv list(sprintf(nil "y%d" n) "drawing"))
          when(set
            sets = cons(set sets)
            set->enable = t
            atbDrawText(set xCoord(car(box)) yCoord(car(box)) + 2 * n * size sprintf(nil "colour %d" n) size)
          ))
        t))
    )
    report = strcat(report atbTry("hiZoomIn" lambda(() atbZoomTo(win cv box) t) t))
    report = strcat(report car(errset(atbFacts(cv) nil)) || "")
    report = strcat(report
      sprintf(nil "%-26s %s\n" "dimming properties" if(names buildString(names " ") "none listed")))
    report = strcat(report sprintf(nil "%-26s %s\n" "design untouched"
      cond((dirty "cannot tell, it had unsaved changes before") (cv~>modifiedButNotSaved "NO, it is marked as modified")
        (t "yes"))))
    setarray(atbMarks "self-test"
      mapcar(lambda((s) list(nil 'target "self-test" 'note "" 'color 1 'box box 'set s 'mute nil 'sure t)) sets))
    hiRedraw(win)
    printf("%s" report)
    strcat(report
      if(sets
        strcat("On the screen now: a frame, a diagonal, and the words colour 1 to colour 9, each in its colour.\n"
          "If any of that is missing, say so. atbShowClear() removes it, atbShowRedraw() brings your own marks back.\n")
        "Nothing could be drawn.\n"))
  )
)

printf("atb: atbShow is ready; atbShowTest() checks it on the open window\n")
