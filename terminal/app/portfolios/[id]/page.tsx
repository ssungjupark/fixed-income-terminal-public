import {Portfolios} from '../desk';
export default async function Page({params}:{params:Promise<{id:string}>}){return <Portfolios id={(await params).id}/>}
