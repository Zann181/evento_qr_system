import uuid
import qrcode
from io import BytesIO
from django.core.files import File
from django.db import models
from django.contrib.auth.models import User, Group
from PIL import Image

# Crear grupos automáticamente
def crear_grupos():
    entrada_group, created = Group.objects.get_or_create(name='Entrada')
    barra_group, created = Group.objects.get_or_create(name='Barra')
    admin_group, created = Group.objects.get_or_create(name='Admin')

class PerfilUsuario(models.Model):
    ROLES = [
        ('entrada', 'Personal de Entrada'),
        ('barra', 'Personal de Barra'),
        ('admin', 'Administrador'),
    ]
    
    usuario = models.OneToOneField(User, on_delete=models.CASCADE)
    rol = models.CharField(max_length=20, choices=ROLES)
    activo = models.BooleanField(default=True)
    
    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        # Asignar al grupo correspondiente
        self.usuario.groups.clear()
        group, created = Group.objects.get_or_create(name=self.get_rol_display())
        self.usuario.groups.add(group)
    
    def __str__(self):
        return f"{self.usuario.username} - {self.get_rol_display()}"

class Categoria(models.Model):
    nombre = models.CharField(max_length=50, unique=True)
    consumos_incluidos = models.IntegerField(default=0)
    
    def __str__(self):
        return self.nombre

class Asistente(models.Model):
    nombre = models.CharField(max_length=100)
    cc = models.CharField(max_length=20, unique=True, primary_key=True)
    numero = models.CharField(max_length=20)
    correo = models.EmailField()
    categoria = models.ForeignKey(Categoria, on_delete=models.CASCADE)
    
    # Campos QR
    codigo_qr = models.CharField(max_length=100, unique=True, blank=True)
    qr_image = models.ImageField(upload_to='qr_codes/', blank=True)
    
    # Control entrada
    ha_ingresado = models.BooleanField(default=False)
    fecha_ingreso = models.DateTimeField(null=True, blank=True)
    usuario_entrada = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='ingresos_verificados')
    
    # Consumos
    consumos_disponibles = models.IntegerField(default=0)
    
    fecha_registro = models.DateTimeField(auto_now_add=True)
    creado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='asistentes_creados')
    
    def save(self, *args, **kwargs):
        if not self.codigo_qr:
            self.codigo_qr = str(uuid.uuid4())
        
        if not self.consumos_disponibles:
            self.consumos_disponibles = self.categoria.consumos_incluidos
            
        super().save(*args, **kwargs)
        
        if not self.qr_image:
            self.generar_qr()
    
    def generar_qr(self):
        qr = qrcode.QRCode(version=1, box_size=10, border=4)
        qr.add_data(self.codigo_qr)
        qr.make(fit=True)
        
        img = qr.make_image(fill_color="black", back_color="white")
        buffer = BytesIO()
        img.save(buffer, 'PNG')
        buffer.seek(0)
        
        filename = f'qr_{self.cc}.png'
        self.qr_image.save(filename, File(buffer), save=False)
        self.save(update_fields=['qr_image'])
    
    def __str__(self):
        return f"{self.nombre} - {self.cc}"

class Producto(models.Model):
    nombre = models.CharField(max_length=100)
    descripcion = models.TextField(blank=True)
    precio = models.DecimalField(max_digits=10, decimal_places=2)
    stock = models.IntegerField(default=0)
    stock_minimo = models.IntegerField(default=5)
    activo = models.BooleanField(default=True)
    creado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return self.nombre
    
    @property
    def necesita_stock(self):
        return self.stock <= self.stock_minimo

class MovimientoStock(models.Model):
    TIPOS = [
        ('entrada', 'Entrada de Stock'),
        ('salida', 'Salida de Stock'),
        ('ajuste', 'Ajuste de Inventario'),
        ('venta', 'Venta'),
    ]
    
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE)
    tipo = models.CharField(max_length=10, choices=TIPOS)
    cantidad = models.IntegerField()
    observacion = models.CharField(max_length=200, blank=True)
    fecha = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(User, on_delete=models.CASCADE)
    
    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        
        if self.tipo == 'entrada':
            self.producto.stock += self.cantidad
        elif self.tipo in ['salida', 'venta']:
            self.producto.stock -= self.cantidad
        elif self.tipo == 'ajuste':
            self.producto.stock = self.cantidad
            
        self.producto.save()
    
    def __str__(self):
        return f"{self.producto.nombre} - {self.tipo} - {self.cantidad}"

class VentaBarra(models.Model):
    asistente = models.ForeignKey(Asistente, on_delete=models.SET_NULL, null=True, blank=True)
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE)
    cantidad = models.IntegerField()
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    total = models.DecimalField(max_digits=10, decimal_places=2)
    usa_consumo_incluido = models.BooleanField(default=False)
    fecha = models.DateTimeField(auto_now_add=True)
    vendedor = models.ForeignKey(User, on_delete=models.CASCADE)
    
    def save(self, *args, **kwargs):
        self.total = self.cantidad * self.precio_unitario
        super().save(*args, **kwargs)
        
        # Crear movimiento de stock
        MovimientoStock.objects.create(
            producto=self.producto,
            tipo='venta',
            cantidad=self.cantidad,
            observacion=f'Venta a {self.asistente.nombre if self.asistente else "Cliente general"}',
            usuario=self.vendedor
        )
        
        # Si usa consumo incluido, descontar del asistente
        if self.usa_consumo_incluido and self.asistente:
            self.asistente.consumos_disponibles -= self.cantidad
            self.asistente.save()
    
    def __str__(self):
        cliente = self.asistente.nombre if self.asistente else "Cliente General"
        return f"Venta a {cliente} - {self.producto.nombre} x{self.cantidad}"