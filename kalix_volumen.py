"""Volumen maestro de la salida multimedia predeterminada de Windows."""


def fijar_nivel(control, porcentaje):
    control.SetMasterVolumeLevelScalar(max(0, min(100, porcentaje)) / 100, None)
    control.SetMute(0, None)


class SalidaWindows:
    def __init__(self):
        self.dispositivo = None

    def _predeterminada(self):
        from pycaw.pycaw import AudioUtilities, EDataFlow, ERole

        endpoint = AudioUtilities.GetDeviceEnumerator().GetDefaultAudioEndpoint(
            EDataFlow.eRender.value, ERole.eMultimedia.value)
        if self.dispositivo is None or endpoint.GetId() != self.dispositivo.id:
            self.dispositivo = AudioUtilities.CreateDevice(endpoint)
        return self.dispositivo

    def leer(self):
        dispositivo = self._predeterminada()
        control = dispositivo.EndpointVolume
        return (dispositivo.id, dispositivo.FriendlyName or "Salida predeterminada",
                round(100 * control.GetMasterVolumeLevelScalar()), bool(control.GetMute()))

    def cambiar(self, identificador, porcentaje=None):
        dispositivo = self._predeterminada()
        if identificador != dispositivo.id:
            return False
        control = dispositivo.EndpointVolume
        if porcentaje is None:
            control.SetMute(int(not control.GetMute()), None)
        else:
            fijar_nivel(control, porcentaje)
        return True
