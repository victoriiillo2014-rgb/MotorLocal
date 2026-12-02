from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import *
from motorlocal.config import ensure_data_layout
from motorlocal.infrastructure.database.manager import DatabaseManager
from motorlocal.core.image_importer import ImageImporter
from motorlocal.core.visual_library import VisualLibrary
from motorlocal.modules.pelo.service import HairService
class MainWindow(QMainWindow):
 def __init__(self):
  super().__init__(); self.setWindowTitle("MotorLocal 0.1 — Pelo"); self.resize(960,620); self.root=ensure_data_layout(); self.dbs=DatabaseManager(self.root); self.importer=ImageImporter(self.root,self.dbs.central()); self.library=VisualLibrary(self.root,self.dbs.central()); self.hair=HairService(self.dbs.module("pelo"))
  base=QWidget(); self.setCentralWidget(base); lay=QVBoxLayout(base); bar=QHBoxLayout(); self.btn=QPushButton("Importar fotografías"); self.classify=QPushButton("Clasificar en Pelo"); self.refresh=QPushButton("Actualizar"); [bar.addWidget(x) for x in (self.btn,self.classify,self.refresh)]; lay.addLayout(bar); split=QSplitter(); self.list=QListWidget(); self.preview=QLabel("Selecciona una imagen"); self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter); self.preview.setMinimumSize(320,320); split.addWidget(self.list); split.addWidget(self.preview); lay.addWidget(split); self.status=QLabel(str(self.root)); lay.addWidget(self.status); self.btn.clicked.connect(self.import_images); self.refresh.clicked.connect(self.load); self.list.currentItemChanged.connect(self.show_image); self.classify.clicked.connect(self.classify_image); self.load()
 def load(self):
  self.list.clear()
  for r in self.library.list_images():
   it=QListWidgetItem(f"{r['original_name']} ({r['width']}×{r['height']})"); it.setData(Qt.ItemDataRole.UserRole,r['image_id']); self.list.addItem(it)
  self.status.setText(f"{self.list.count()} imágenes · {self.root}")
 def import_images(self):
  paths,_=QFileDialog.getOpenFileNames(self,"Importar imágenes","","Imágenes (*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff)"); added=dups=0; errors=[]
  for p in paths:
   try: _,new=self.importer.import_image(p); added+=int(new); dups+=int(not new)
   except Exception as e: errors.append(Path(p).name+": "+str(e))
  self.load(); QMessageBox.information(self,"Importación",f"Nuevas: {added} · duplicadas: {dups}"+("\n"+"\n".join(errors) if errors else ""))
 def show_image(self,item,previous=None):
  if not item: self.preview.clear(); return
  pix=QPixmap(str(self.library.thumbnail(item.data(Qt.ItemDataRole.UserRole))))
  if not pix.isNull(): self.preview.setPixmap(pix.scaled(self.preview.size(),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
 def classify_image(self):
  item=self.list.currentItem()
  if not item: QMessageBox.warning(self,"Selecciona imagen","Selecciona primero una fotografía."); return
  d=QDialog(self); d.setWindowTitle("Clasificación de Pelo"); form=QFormLayout(d); fields={}
  options={"Color":["No especificado","Negro","Castaño oscuro","Castaño medio","Castaño claro","Rubio","Pelirrojo","Canoso","Fantasía","Personalizado"],"Longitud":["No especificado","Rapado","Corto","A los hombros","Media espalda","Largo","Muy largo"],"Textura":["No especificado","Liso","Ondulado","Rizado","Muy rizado","Afro","Mixto"],"Flequillo":["No especificado","Sin flequillo","Recto","De cortina","Lateral","Abierto","Microflequillo"],"Peinado":["No especificado","Suelto","Coleta alta","Coleta baja","Moño","Semirrecogido","Trenzado","Ondas","Bob","Pixie","Wolf cut"]}
  for name,vals in options.items(): c=QComboBox(); c.addItems(vals); fields[name]=c; form.addRow(name,c)
  notes=QLineEdit(); form.addRow("Notas",notes); buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel); buttons.accepted.connect(d.accept); buttons.rejected.connect(d.reject); form.addRow(buttons)
  if d.exec()==QDialog.DialogCode.Accepted:
   attrs={k:v.currentText() for k,v in fields.items() if v.currentIndex()!=0}
   if not attrs: QMessageBox.warning(self,"Sin datos","Selecciona alguna característica."); return
   self.hair.save(item.data(Qt.ItemDataRole.UserRole),attrs,notes.text()); QMessageBox.information(self,"Guardado","Referencia de Pelo guardada.")
 def closeEvent(self,event): self.dbs.close(); super().closeEvent(event)
