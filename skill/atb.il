;; analog-toolbelt menu for Virtuoso Layout Suite.
;;
;; In .cdsinit:
;;   atbCommand = "/path/to/atb.pyz"            ; or "atb" when it is on PATH
;;   atbStack   = "/path/to/my-process.json"    ; optional for the built-in stacks
;;   atbLayerMap = "/path/to/stream.layermap"   ; optional; the PDK default is used without it
;;   atbBrowser = "firefox"                     ; optional
;;   load("/path/to/atb.il")
;;
;; The menu streams out the open layout with strmout, builds the page in ~/.atb (or atbDir) and
;; opens the browser. The design data is only read.

unless(boundp('atbCommand) atbCommand = "atb")
unless(boundp('atbStack) atbStack = nil)
unless(boundp('atbLayerMap) atbLayerMap = nil)
unless(boundp('atbBrowser) atbBrowser = "firefox")
unless(boundp('atbDspf) atbDspf = "")
;; The page contains the layout, so it goes to a directory only you can read, not to /tmp.
unless(boundp('atbDir) atbDir = strcat(getShellEnvVar("HOME") "/.atb"))

procedure(atbQuote(text)
  ; single quotes for the shell; a quote inside a path is refused rather than guessed at
  when(index(text "'") error("atb: a path must not contain a quote: %s" text))
  strcat("'" text "'")
)

procedure(atbRunView(dspf)
  prog((cv dir gds page log command)
    cv = geGetEditCellView()
    unless(cv && cv~>cellViewType == "maskLayout"
      warn("atb: open a layout first\n")
      return(nil)
    )
    when(cv~>modifiedButNotSaved
      warn("atb: the layout has unsaved changes; save it first, the page shows what is on disk\n")
    )
    dir = atbDir
    unless(isDir(dir) createDir(dir))
    sh(strcat("chmod 700 " atbQuote(dir)))
    gds = strcat(dir "/" cv~>cellName ".gds")
    page = strcat(dir "/" cv~>cellName ".html")
    log = strcat(dir "/" cv~>cellName ".log")
    command = strcat(
      "strmout -library " atbQuote(cv~>libName)
      " -topCell " atbQuote(cv~>cellName)
      " -view " atbQuote(cv~>viewName)
      " -strmFile " atbQuote(gds)
      " -runDir " atbQuote(getWorkingDir())
      " -logFile " atbQuote(strcat(dir "/strmout.log"))
      if(atbLayerMap strcat(" -layerMap " atbQuote(atbLayerMap)) "")
      " > " atbQuote(log) " 2>&1 && "
      atbCommand " view " atbQuote(gds)
      " --cell " atbQuote(cv~>cellName)
      if(atbStack strcat(" --stack " atbQuote(atbStack)) "")
      if(dspf && dspf != "" strcat(" --dspf " atbQuote(dspf)) "")
      " -o " atbQuote(page)
      " >> " atbQuote(log) " 2>&1 && "
      atbBrowser " " atbQuote(page)
    )
    printf("atb: working on %s; log in %s\n" cv~>cellName log)
    ipcBeginProcess(command "" nil nil
      lambda((process status)
        unless(status == 0 warn("atb: failed, see %s\n" log))))
    return(t)
  )
)

procedure(atbFormDone(form)
  atbDspf = form->dspf->value
  atbRunView(atbDspf)
)

procedure(atbShowForm()
  hiDisplayForm(
    hiCreateAppForm(
      ?name gensym("atbForm")
      ?formTitle "3D view with parasitics"
      ?callback "atbFormDone(hiGetCurrentForm())"
      ?fields list(
        hiCreateStringField(?name 'dspf ?prompt "Extracted netlist (DSPF)" ?value atbDspf))))
)

procedure(atbMenu(_args)
  list(
    hiCreatePulldownMenu('atbPulldown "Toolbelt"
      list(
        hiCreateMenuItem(?name 'atbView ?itemText "3D view" ?callback "atbRunView(nil)")
        hiCreateMenuItem(?name 'atbViewRc ?itemText "3D view with parasitics..." ?callback "atbShowForm()"))))
)

deRegUserTriggers("maskLayout" nil 'atbMenu nil)
printf("atb: menu ready; open or reopen a layout window\n")
