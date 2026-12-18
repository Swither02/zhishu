"""Ask only the local Zhishu instance to exit, without killing Python processes."""
import http.client
import sys
import time


def stop(port=8765):
    def request(method, path):
        connection=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
        try:
            headers={'Origin':f'http://127.0.0.1:{port}','X-Shiye':'1'}
            connection.request(method,path,headers=headers)
            response=connection.getresponse()
            return response.status,response.read(64)
        finally:
            connection.close()

    try:
        health=request('GET','/health')
    except ConnectionRefusedError:
        return '知枢服务已经关闭。'
    if health!=(200,b'shiye-ready'):
        raise RuntimeError('本机端口被其他程序占用，未发送关闭请求。')
    if request('POST','/api/exit')[0]!=200:
        raise RuntimeError('未能关闭，请在知枢的偏好设置中退出。')
    for _ in range(40):
        time.sleep(.25)
        try:
            if request('GET','/health')!=health:
                break
        except (ConnectionRefusedError,ConnectionResetError,http.client.RemoteDisconnected):
            return '知枢服务已关闭。'
    raise RuntimeError('已发送退出请求，请稍后检查知枢是否已关闭。')


if __name__=='__main__':
    try:
        print(stop())
        if sys.stdout.isatty():
            time.sleep(2)
    except (OSError,http.client.HTTPException,RuntimeError) as error:
        print('无法确认关闭状态。',error)
        raise SystemExit(1)
