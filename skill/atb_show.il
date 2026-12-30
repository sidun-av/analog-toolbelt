;; analog-toolbelt: point at things in the open schematic and layout windows.
;;
;;   load("/path/to/atb_show.il")
;;
;;   atbShow("M5" ?note "leaves saturation at ss, -40 C")        an instance
;;   atbShow("net:VOUT1" ?note "210 Ohm, one via")               a net
;;   atbShow(list(1.2:3.4 5.6:7.8) ?view "layout")               an area; a list of areas works too
;;   atbShowFit()      zoom to all marks          atbShowRedraw()  draw them again
;;   atbShowList()     what is marked             atbShowClear()   take everything away
;;   atbShowTest()     try every call on the open window and report which ones work here
;;
;; Marks are highlight sets: an overlay on the window. The cellview is not changed, and read-only is fine.
;; Colours are the numbers 1 to 9, the layers y1 to y9 (drawing); atbShowTest() draws them all.

unless(boundp('atbMarks) atbMarks = makeTable("atbMarks" nil))
unless(boundp('atbShapeLimit) atbShapeLimit = 2000)      ; a bigger net is shown by its outline only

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

;; The window to draw in: the current one if it fits, else the only one that does. Never a guess.
procedure(atbWindow(view cell)
  let((fit places now)
    fit = setof(w hiGetWindowList()
      w~>cellView && (!view || w~>cellView~>viewName == view) && (!cell || w~>cellView~>cellName == cell))
    now = hiGetCurrentWindow()
    foreach(w fit
      unless(member(atbPlace(w~>cellView) places) places = cons(atbPlace(w~>cellView) places))
    )
    cond(
      (!fit
        error("atb: no open window shows %s; open it first"
          if(view || cell strcat(if(cell cell "any cell") " " if(view view "")) "a schematic or a layout")))
      (member(now fit) now)
      (length(places) == 1 car(fit))
      (t error("atb: several windows are open (%s); say which with ?view and ?cell" buildString(places ", ")))
    )
  )
)

;; Layout XL calls the devices of M5 "|M5" and "|M5.1", "|M5.2"; they are all M5.
procedure(atbInstances(cv name)
  let((exact bar)
    exact = dbFindAnyInstByName(cv name)
    bar = strcat("|" name)
    cond(
      (exact list(exact))
      (cv~>cellViewType == "maskLayout"
        setof(i cv~>instances
          i~>name == bar || strncmp(i~>name strcat(bar ".") strlen(bar) + 1) == 0))
      (t nil)
    )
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

procedure(atbNetShapes(cv name)
  let((net shapes)
    net = dbFindNetByName(cv name)
    unless(net
      error("atb: no net %s in %s%s" name atbPlace(cv)
        if(cv~>cellViewType == "maskLayout" "; if this layout has no connectivity use 'atb where'" "")))
    shapes = setof(f net~>figs f)
    foreach(pin net~>term~>pins
      when(pin && pin~>fig shapes = cons(pin~>fig shapes))
    )
    unless(shapes
      error("atb: net %s has no shapes in %s; for a layout without connectivity use 'atb where'" name atbPlace(cv)))
    shapes
  )
)

;; What to draw for a target: list(shapes box remark). A shape is a box or a database figure.
procedure(atbResolve(cv target)
  let((shapes box found)
    cond(
      (atbIsBox(target) list(list(target) atbUnion(list(target)) ""))
      (listp(target) && target && !exists(b target !atbIsBox(b)) list(target atbUnion(target) ""))
      (stringp(target) && strncmp(target "net:" 4) == 0
        shapes = atbNetShapes(cv substring(target 5 strlen(target)))
        box = atbUnion(mapcar(lambda((f) f~>bBox) shapes))
        if(length(shapes) > atbShapeLimit
          list(list(box) box sprintf(nil "; %d shapes, so only the outline" length(shapes)))
          list(shapes box "")))
      (stringp(target) && target != ""
        found = atbInstances(cv target)
        unless(found atbNoInstance(cv target))
        shapes = mapcar(lambda((i) i~>bBox) found)
        list(shapes atbUnion(shapes) if(length(found) > 1 sprintf(nil "; %d devices" length(found)) "")))
      (t error("atb: point at \"M5\", \"net:OUT\", list(x0:y0 x1:y1) or a list of those boxes"))
    )
  )
)

procedure(atbDrawShape(set shape)
  cond(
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
  car(errset(geAddHilightLabel(set list(x y) text "lowerLeft" "R0" "stick" height t) nil)) ||
    geAddHilightLabel(set list(x y) text "lowerLeft" "R0" "stick" height)
)

procedure(atbViewHeight(win)
  let(((view car(errset(hiGetViewBBox(win) nil)) || win~>cellView~>bBox))
    abs(yCoord(cadr(view)) - yCoord(car(view)))
  )
)

;; The note stands above the marked place, its size follows the view.
procedure(atbDraw(win cv mark)
  let((set height x y (shapes car(atbResolve(cv mark->target))))
    set = geCreateHilightSet(cv list(sprintf(nil "y%d" mark->color) "drawing"))
    unless(set error("atb: this process has no colour %d; try another ?color" mark->color))
    mark->set = set
    foreach(s shapes atbDrawShape(set s))
    height = atbViewHeight(win) / 40.0
    x = xCoord(car(mark->box))
    y = yCoord(cadr(mark->box)) + 0.6 * height
    foreach(line reverse(atbLines(mark->note 28))
      atbDrawText(set x y line height)
      y = y + 1.5 * height
    )
    set->enable = t
    set
  )
)

procedure(atbErase(mark)
  when(mark->set
    errset(geDeleteHilightSet(mark->set) nil)
    mark->set = nil
  )
)

;; Three times the size of the target, but never so close that the surroundings are lost.
procedure(atbZoom(win cv box)
  let((w h cx cy (least if(cv~>cellViewType == "maskLayout" 2.0 3.0)))
    w = xCoord(cadr(box)) - xCoord(car(box))
    h = yCoord(cadr(box)) - yCoord(car(box))
    cx = (xCoord(car(box)) + xCoord(cadr(box))) / 2.0
    cy = (yCoord(car(box)) + yCoord(cadr(box))) / 2.0
    h = 1.5 * max(h w / 1.5 least / 3.0)
    hiZoomIn(win list(list(cx - 1.5 * h cy - h) list(cx + 1.5 * h cy + h)))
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

procedure(atbShow(target @key (note "") (color nil) (zoom t) (view nil) (cell nil))
  let((win cv found mark marks)
    win = atbWindow(view cell)
    cv = geGetEditCellView(win)
    found = atbResolve(cv target)
    marks = setof(m arrayref(atbMarks atbPlace(cv)) !equal(m->target target))
    mark = list(nil 'target target 'note note 'color if(color color atbNextColor(marks)) 'box cadr(found) 'set nil)
    when(zoom atbZoom(win cv cadr(found)))
    atbDraw(win cv mark)
    foreach(m arrayref(atbMarks atbPlace(cv))      ; the old mark goes only after the new one is there
      when(equal(m->target target) atbErase(m))
    )
    setarray(atbMarks atbPlace(cv) append(marks list(mark)))
    hiRedraw(win)
    sprintf(nil "marked in %s, colour %d%s" atbPlace(cv) mark->color caddr(found))
  )
)

procedure(atbShowRedraw(@key (view nil) (cell nil))
  let((win cv found (lost 0) (drawn 0))
    win = atbWindow(view cell)
    cv = geGetEditCellView(win)
    foreach(m arrayref(atbMarks atbPlace(cv))
      found = errset(atbResolve(cv m->target) nil)      ; the device may have been deleted or renamed
      atbErase(m)
      if(found && errset(atbDraw(win cv m) nil) drawn = drawn + 1 lost = lost + 1)
    )
    hiRedraw(win)
    strcat(sprintf(nil "%d marks in %s" drawn atbPlace(cv))
      if(lost > 0 sprintf(nil "; %d no longer found" lost) ""))
  )
)

procedure(atbShowFit(@key (view nil) (cell nil))
  let((win cv marks)
    win = atbWindow(view cell)
    cv = geGetEditCellView(win)
    marks = arrayref(atbMarks atbPlace(cv))
    unless(marks error("atb: nothing is marked in %s" atbPlace(cv)))
    atbZoom(win cv atbUnion(mapcar(lambda((m) m->box) marks)))
    atbShowRedraw(?view cv~>viewName ?cell cv~>cellName)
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
        all = cons(sprintf(nil "%s: %L, colour %d, %s" place m->target m->color m->note) all)
      )
    )
    reverse(all)
  )
)

procedure(atbShowClear()
  let(((n 0))
    foreach(place atbPlaces()          ; a copy: the table changes on the way
      foreach(m arrayref(atbMarks place)
        atbErase(m)
        n = n + 1
      )
      setarray(atbMarks place nil)
    )
    foreach(w hiGetWindowList()
      when(w~>cellView hiRedraw(w))
    )
    sprintf(nil "%d marks removed" n)
  )
)

;; ---- self-test: no names of yours in the report, so it can be sent to someone ----

procedure(atbTry(name action possible)
  let(((result when(possible errset(funcall(action) nil))))
    sprintf(nil "%-24s %s\n" name
      cond((!possible "nothing here to try it on") ((result && car(result)) "works") (t "DOES NOT WORK")))
  )
)

procedure(atbShowTest(@key (view nil) (cell nil))
  let((win cv set sets box size dirty (report ""))
    win = atbWindow(view cell)
    cv = geGetEditCellView(win)
    foreach(m arrayref(atbMarks "self-test") atbErase(m))
    box = cv~>bBox
    size = max(yCoord(cadr(box)) - yCoord(car(box)) 1.0) / 20.0
    dirty = cv~>modifiedButNotSaved
    report = sprintf(nil "atb show test, %s, %s\n" cv~>cellViewType getVersion())
    foreach(step list(
        list("negative coordinates" lambda(() length(list(-1.5:-2.5 -3.5:4.5)) == 2))
        list("geCreateHilightSet" lambda(() set = geCreateHilightSet(cv list("y1" "drawing"))))
        list("geAddHilightRectangle" lambda(() geAddHilightRectangle(set box)))
        list("geAddHilightLine" lambda(() geAddHilightLine(set list(car(box) cadr(box)))))
        list("geAddHilightFig" lambda(() geAddHilightFig(set car(cv~>shapes))) cv~>shapes)
        list("geAddHilightLabel" lambda(() atbDrawText(set xCoord(car(box)) yCoord(cadr(box)) "atb" size)))
        list("enable" lambda(() set->enable = t))
        list("dbFindAnyInstByName" lambda(() dbFindAnyInstByName(cv car(cv~>instances)~>name)) cv~>instances)
        list("dbFindNetByName" lambda(() dbFindNetByName(cv car(cv~>nets)~>name)) cv~>nets)
        list("net figures" lambda(() exists(n cv~>nets n~>figs)) cv~>nets)
        list("hiGetViewBBox" lambda(() hiGetViewBBox(win)))
        list("hiZoomIn" lambda(() hiZoomIn(win box) t))
        list("geDeleteHilightSet" lambda(() geDeleteHilightSet(set))))
      report = strcat(report atbTry(car(step) cadr(step) length(step) == 2 || caddr(step)))
    )
    foreach(n '(1 2 3 4 5 6 7 8 9)
      report = strcat(report atbTry(sprintf(nil "colour %d" n)
        lambda(()
          set = geCreateHilightSet(cv list(sprintf(nil "y%d" n) "drawing"))
          when(set
            atbDrawText(set xCoord(car(box)) yCoord(car(box)) + 2 * n * size sprintf(nil "colour %d" n) size)
            set->enable = t
            sets = cons(set sets)
          ))
        t))
    )
    report = strcat(report sprintf(nil "%-24s %s\n" "design untouched"
      if(cv~>modifiedButNotSaved == dirty "yes" "NO, it is marked as modified")))
    setarray(atbMarks "self-test" mapcar(lambda((s) list(nil 'target "test" 'note "" 'color 1 'set s)) sets))
    hiRedraw(win)
    printf("%s" report)
    strcat(report "The nine colours are on the screen now; atbShowClear() removes them.\n")
  )
)

printf("atb: atbShow is ready; atbShowTest() checks it on the open window\n")
